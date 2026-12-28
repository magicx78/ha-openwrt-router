"""Internet pause per device: put the rpcd plugin on the gateway, take it off.

The two files and the shell commands are in :mod:`pause_files`.

Both actions are critical for the enterprise core's guard: an administrator
sees the files and agrees, the agreement is bound to the router and to the
exact content (SHA-256), works once and is audited. The transport is the
core's SSH with a confirmed host key; there is no other way in.

The dialog calls :meth:`PauseInstaller.async_request` when it shows the step
and :meth:`PauseInstaller.async_run` when the administrator agreed.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Final

from homeassistant.core import Context, HomeAssistant

from . import pause_engine
from .api import (
    OpenWrtAuthError,
    OpenWrtConnectionError,
    OpenWrtHostKeyError,
    OpenWrtMethodNotFoundError,
    OpenWrtResponseError,
    OpenWrtTimeoutError,
)
from .change_log import Change, async_record_change
from .core_errors import ConfigApiError
from .core_models import (
    ActionClass,
    Actor,
    EventResult,
    Severity,
    binding_checksum,
)
from .pause_files import (
    ACL_PATH,
    PLUGIN_PATH,
    REPLY,
    install_command,
    load_router_files,
    remove_command,
)
from .pause_model import is_pausable_mac, parse_reply

_LOGGER = logging.getLogger(__name__)

MODULE: Final = "internet_pause"
EVENT_PREFIX: Final = f"{MODULE}."

_SSH_TIMEOUT_S: Final = 30.0
_SSH_MAX_OUTPUT: Final = 4096
# rpcd restarts: wait before each try to reach the plugin.
_CONFIRM_DELAYS_S: Final = (2.0, 2.0, 4.0)

_ROUTER_ERRORS = (
    OpenWrtAuthError,
    OpenWrtConnectionError,
    OpenWrtMethodNotFoundError,
    OpenWrtResponseError,
    OpenWrtTimeoutError,
)


class PauseAction(StrEnum):
    """The two guarded actions."""

    INSTALL = f"{MODULE}.install"
    REMOVE = f"{MODULE}.remove"


class PauseInstallError(Exception):
    """Not done, or not confirmed; ``reason`` is a fixed code."""

    def __init__(self, reason: str) -> None:
        """Keep the code; the text carries nothing else."""
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class InstallResult:
    """``client_macs``: Home Assistant as the gateway sees it, () if the
    gateway has no neighbour entry (Home Assistant is behind another router)."""

    client_macs: tuple[str, ...] = ()


# --- the router's answer --------------------------------------------------


def parse_output(output: str | bytes) -> InstallResult:
    """Read the lines of the commands above.

    Raises:
        PauseInstallError: the router refused or gave no clear answer.
    """
    text = output if isinstance(output, str) else output.decode(errors="replace")
    done = False
    macs: list[str] = []
    for line in text.splitlines():
        match line.split():
            case [mark, "error", reason] if mark == REPLY:
                raise PauseInstallError(reason)
            case [mark, "ok"] if mark == REPLY:
                done = True
            case [mark, "client", value] if mark == REPLY:
                if (mac := is_pausable_mac(value)) and mac not in macs:
                    macs.append(mac)
    if not done:
        raise PauseInstallError("no_answer")
    return InstallResult(tuple(macs))


# --- guarded actions --------------------------------------------------------


@contextlib.contextmanager
def _refusals_as_codes() -> Iterator[None]:
    """The core's refusals as this module's error, with the fixed reason."""
    try:
        yield
    except ConfigApiError as err:
        raise PauseInstallError(str(err.details.get("reason", "refused"))) from err


class PauseInstaller:
    """Install and remove on one gateway."""

    def __init__(self, hass: HomeAssistant, entry_id: str, api: Any) -> None:
        """Nothing is read or sent here."""
        self.hass = hass
        self.entry_id = entry_id
        self._api = api
        self._lock = asyncio.Lock()

    @staticmethod
    def _check_released(action: PauseAction) -> None:
        """Removing stays possible when a later version is locked again."""
        if action is not PauseAction.REMOVE and not pause_engine.pause_released():
            raise PauseInstallError("not_released")

    def _core(self) -> tuple[Any, Any, str]:
        """(security actions, Configuration API, router id)."""
        from .enterprise_core import async_get_core

        core = async_get_core(self.hass)
        if core is None or core.closed or not core.loaded:
            raise PauseInstallError("core_not_running")
        api = core.manager.api(1)
        with _refusals_as_codes():
            router_id = api.registry.get_by_entry(self.entry_id).router_id
        for action in PauseAction:
            api.guard.register_action(
                action.value, ActionClass.CRITICAL, module=MODULE, admin_user_only=True
            )
        return core.security, api, router_id

    async def _async_checksum(self, action: PauseAction, router_id: str) -> str:
        files = await self.hass.async_add_executor_job(load_router_files)
        return binding_checksum(router_id, action.value, files.checksum)

    async def async_request(self, action: PauseAction, *, actor: Actor) -> str:
        """Ask for the approval; its id. Nothing is written.

        Raises:
            PauseInstallError: ``host_key_pending`` when an administrator must
                confirm the router's SSH key first, or the core's refusal.
        """
        self._check_released(action)
        security, api, router_id = self._core()
        with _refusals_as_codes():
            verified = await api.guard.async_verify_actor(actor)
            if verified.is_admin:  # anyone else is refused (and audited) below
                await self._async_host_key(security, api, router_id)
            decision = api.guard.authorize(
                action.value,
                router_id,
                verified,
                checksum=await self._async_checksum(action, router_id),
            )
        if decision.approval_request is None:
            raise PauseInstallError(str(decision.reason or "refused"))
        return str(decision.approval_request.approval_id)

    async def _async_host_key(self, security: Any, api: Any, router_id: str) -> None:
        """Only a confirmed SSH key; a first contact reads it without a login."""
        if api.ssh_pin_status(router_id)["state"] == "none":
            await self._async_ssh(security, router_id, "true")
        if api.ssh_pin_status(router_id)["state"] != "pinned":
            raise PauseInstallError("host_key_pending")

    def pending_fingerprint(self) -> str | None:
        """The router's SSH key an administrator has to compare and confirm."""
        _security, api, router_id = self._core()
        with _refusals_as_codes():
            return api.ssh_pin_status(router_id)["pending_fingerprint"]

    async def async_confirm_host_key(self, fingerprint: str, *, actor: Actor) -> None:
        """Trust the key the administrator was shown, and only that one."""
        _security, api, router_id = self._core()
        if self.pending_fingerprint() != fingerprint:
            raise PauseInstallError("host_key_changed")
        with _refusals_as_codes():
            approval = await api.async_request_ssh_pin_confirm(router_id, actor=actor)
            if approval.subject_id != fingerprint:
                raise PauseInstallError("host_key_changed")
            await api.async_approve(approval.approval_id, actor=actor)
            await api.async_confirm_ssh_pin(approval.approval_id, actor=actor)

    async def _async_ssh(self, security: Any, router_id: str, command: str) -> Any:
        try:
            result = await security.async_ssh_run(
                router_id, command, _SSH_TIMEOUT_S, False, _SSH_MAX_OUTPUT
            )
        except OpenWrtHostKeyError as err:
            reason = "host_key_pending" if err.reason == "pin_pending" else "host_key"
            raise PauseInstallError(reason) from err
        except _ROUTER_ERRORS as err:
            _LOGGER.debug("Internet pause: SSH failed (%s)", type(err).__name__)
            raise PauseInstallError("ssh_failed") from err
        return result.stdout

    async def async_run(
        self, approval_id: str, *, actor: Actor
    ) -> tuple[PauseAction, InstallResult]:
        """The administrator agreed: approve, use the approval once, carry out.

        Raises:
            PauseInstallError: refused, failed or not confirmed. The audit
                says which; a repeated try needs a new approval.
        """
        security, api, router_id = self._core()
        async with self._lock:
            with _refusals_as_codes():
                verified = await api.guard.async_verify_actor(actor)
                asked = api.guard.get_approval(approval_id).action
                if asked not in list(PauseAction):  # another module's request
                    raise PauseInstallError("not_allowed")
                action = PauseAction(asked)
                self._check_released(action)
                checksum = await self._async_checksum(action, router_id)
                api.guard.approve(approval_id, actor=verified)
                decision = api.guard.authorize(
                    action.value,
                    router_id,
                    verified,
                    checksum=checksum,
                    approval_id=approval_id,
                )
                if decision.authorization is None:
                    raise PauseInstallError(str(decision.reason or "refused"))
                api.guard.consume(
                    decision.authorization,
                    action=action.value,
                    router_id=router_id,
                    checksum=checksum,
                )
            async with self._audited(api, router_id, action, verified.actor):
                if action is PauseAction.INSTALL:
                    return action, await self._async_install(security, router_id)
                return action, parse_output(
                    await self._async_ssh(security, router_id, remove_command())
                )

    async def _async_install(self, security: Any, router_id: str) -> InstallResult:
        files = await self.hass.async_add_executor_job(load_router_files)
        result = parse_output(
            await self._async_ssh(security, router_id, install_command(files))
        )
        # Before the installation the calls were refused, and the API remembers.
        self._api.reset_acl_blocked()
        for delay in _CONFIRM_DELAYS_S:
            await asyncio.sleep(delay)
            try:
                raw = await self._api.async_internet_pause("status")
            except _ROUTER_ERRORS as err:
                _LOGGER.debug("Internet pause not ready (%s)", type(err).__name__)
                self._api.reset_acl_blocked()
                continue
            if parse_reply(raw) is not None:
                return result
        raise PauseInstallError("not_confirmed")

    @contextlib.asynccontextmanager
    async def _audited(
        self, api: Any, router_id: str, action: PauseAction, actor: Actor
    ) -> AsyncIterator[None]:
        """One entry on the security ring: what, by whom, the result."""
        reason = "cancelled"
        try:
            yield
            reason = "ok"
        except PauseInstallError as err:
            reason = err.reason
            raise
        except Exception as err:
            reason = type(err).__name__
            raise
        finally:
            good = reason == "ok"
            if good:
                # Taken back with the other button of its own dialog.
                async_record_change(
                    self.hass,
                    self.entry_id,
                    action.value,
                    Change(kind=action.value, ref=PLUGIN_PATH, final=True),
                    Context(user_id=actor.user_id),
                )
            data = {"reason": reason, "files": [PLUGIN_PATH, ACL_PATH]}
            if action is PauseAction.INSTALL:
                data["way_back"] = f"rm {PLUGIN_PATH} {ACL_PATH}; service rpcd restart"
            self._emit(
                api,
                action.value,
                source=MODULE,
                router_id=router_id,
                entry_id=self.entry_id,
                severity=Severity.WARNING if good else Severity.CRITICAL,
                result=EventResult.SUCCESS if good else EventResult.FAILURE,
                actor=actor,
                data=data,
                security_relevant=True,
            )

    @staticmethod
    def _emit(api: Any, event: str, **kwargs: Any) -> None:
        try:
            try:
                api.emit(event, **kwargs)
            except ValueError:  # first entry of this core
                api.register_event_prefix(EVENT_PREFIX, module=MODULE)
                api.emit(event, **kwargs)
        except Exception as err:  # noqa: BLE001 - the guard has audited the grant
            _LOGGER.warning("Internet pause: not audited (%s)", type(err).__name__)
