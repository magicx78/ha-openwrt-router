"""DHCP of all routers: reading on demand and one careful change at a time.

One :class:`Dhcp` per Home Assistant (docs/dhcp.md). It reads the routers when
an administrator looks at the page, never in a poll, and keeps the answer for
a few minutes. A change

1. reads the router again and checks the change against that answer,
2. asks for an address through another router, to know how it was before,
3. sets it on the router **without saving**; the router takes it back by itself
   (``dhcp_shell``),
4. looks: is the service up, is the range the right one, does the other router
   still get an address,
5. saves it, or takes it back.

Two switches stand before that. :data:`DHCP_CHANGES_RELEASED` is the delivery
latch: while it is False no router is changed, whoever calls, except those of
:data:`DHCP_TRIAL` and there only fixed addresses. ``enabled`` is
the switch in the panel, off until an administrator turns it on.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from ipaddress import IPv4Address
from typing import Any, Final

from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntryState
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from . import dhcp_model as model
from . import dhcp_shell as shell
from .api import OpenWrtAuthError, async_dhcp_command, async_read_dhcp_over_ubus
from .config_snapshot import parse_uci_show
from .const import CONF_HOST, DOMAIN, is_switch_entry
from .heal_guard import ManualAction, async_manual_action
from .oui import lookup_vendor

_LOGGER = logging.getLogger(__name__)

# The delivery latch, as firmware_engine.FIRMWARE_RELEASED: a code constant, no
# option or user can flip it. Opened only with the owner's approval.
DHCP_CHANGES_RELEASED: Final = False
# The one exception: routers whose owner agreed to a supervised first run, as
# the SHA-256 of their config entry id (random, so it names nobody). Only fixed
# addresses of devices, never the range or the server.
DHCP_TRIAL: Final = frozenset(
    {"e7f61cd4e0f382f792d4a98f634a055debb7b0e259504ee18024dc0716bd99d1"}
)

DATA_KEY: Final = f"{DOMAIN}_dhcp"
STORE_KEY: Final = f"{DOMAIN}.dhcp"
STORE_VERSION: Final = 1
KEEP_S: Final = 300.0
KEEP_FAILED_S: Final = 30.0
# Two impatient clicks are one read.
REFRESH_MIN_S: Final = 5.0

# Run states
RUNNING: Final = "running"
DONE: Final = "done"
FAILED: Final = "failed"  # stopped before anything changed
REVERTED: Final = "reverted"  # changed, and back again
UNCLEAR: Final = "unclear"  # the router did not say how it ended
INTERRUPTED: Final = "interrupted"  # Home Assistant restarted

# Phases, also the steps of the panel
CHECKING: Final = "checking"
APPLYING: Final = "applying"
VERIFYING: Final = "verifying"
SAVING: Final = "saving"
GOING_BACK: Final = "going_back"


@dataclass(frozen=True, slots=True)
class Timing:
    """Seconds; the tests use shorter ones."""

    window: int = shell.WINDOW_S
    poll: float = 2.0
    up: float = 60.0  # until the service has to be up
    retry: float = 2.0
    settle: float = 60.0  # after the window, for a router that goes back


class DhcpError(Exception):
    """A refused request; ``reason`` is a fixed code, never router data."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(slots=True)
class Run:
    """The running or the last change."""

    entry_id: str
    title: str
    kind: str
    lines: list[Any]
    edit: dict[str, Any]
    started_at: float
    state: str = RUNNING
    phase: str = CHECKING
    reason: str | None = None
    finished_at: float | None = None
    asked_through: str | None = None  # the router that asked for an address
    undone: bool = False


@dataclass(slots=True)
class _Kept:
    """One router's last answer."""

    at: float  # monotonic
    time: float
    state: str  # ok, limited (without SSH), unreachable, unreadable
    reading: model.Reading | None = None


@dataclass(slots=True)
class Fleet:
    """All routers of one moment."""

    routers: list[model.RouterInput] = field(default_factory=list)
    networks: list[model.Network] = field(default_factory=list)

    def own(self) -> dict[str, str]:
        """MAC -> title of our routers."""
        return {
            mac: r.title
            for r in self.routers
            if r.reading is not None
            for mac in r.reading.links.values()
        }


class _StopRun(Exception):
    """Ends a run with a reason."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def dhcp_changes_released() -> bool:
    """The delivery latch, read at call time."""
    return DHCP_CHANGES_RELEASED is True


def router_released(entry_id: str, section_type: str = "host") -> bool:
    """The latch for one router: open for all, or this one is on trial."""
    if dhcp_changes_released():
        return True
    digest = hashlib.sha256(entry_id.encode()).hexdigest()
    return section_type == "host" and digest in DHCP_TRIAL


class Dhcp:
    """Reads, checks and changes; remembers the last change."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        store: Any = None,
        timing: Timing | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Nothing is read or sent here."""
        self.hass = hass
        self.timing = timing or Timing()
        self.enabled = False
        self.run: Run | None = None
        self.searched_at: float | None = None
        self._foreign: dict[tuple[str, str], str] = {}
        self._store = store or Store(hass, STORE_VERSION, STORE_KEY)
        self._clock = clock
        self._kept: dict[str, _Kept] = {}
        self._lock = asyncio.Lock()
        self._searching = False

    # --- store ------------------------------------------------------------------

    async def async_load(self) -> None:
        """Read the switch and the last change; one a restart cut off has ended."""
        raw = await self._store.async_load()
        if not isinstance(raw, Mapping):
            return
        self.enabled = raw.get("enabled") is True
        if not isinstance(raw.get("run"), Mapping):
            return
        try:
            self.run = Run(**raw["run"])
        except TypeError as err:
            _LOGGER.warning("Last DHCP change not read (%s)", type(err).__name__)
            return
        if self.run.state == RUNNING:
            # Nobody confirmed: the router goes back by itself. Only while
            # saving it may have the new values already.
            state = UNCLEAR if self.run.phase == SAVING else INTERRUPTED
            await self._async_finish(self.run, state)

    async def _async_save(self) -> None:
        await self._store.async_save(
            {"enabled": self.enabled, "run": asdict(self.run) if self.run else None}
        )

    def _released(self) -> bool:
        """Something may be changed: all routers, or one of ours on trial."""
        return any(router_released(e.entry_id) for e in self._entries()) or (
            dhcp_changes_released()
        )

    async def async_set_enabled(self, enabled: bool) -> None:
        """The switch in the panel."""
        if enabled and not self._released():
            raise DhcpError("not_released")
        self.enabled = enabled
        await self._async_save()

    @property
    def running(self) -> bool:
        """A change is under way."""
        return self.run is not None and self.run.state == RUNNING

    # --- routers ------------------------------------------------------------------

    def _entries(self) -> list[Any]:
        return [
            entry
            for entry in self.hass.config_entries.async_entries(DOMAIN)
            if not is_switch_entry(entry)
            and entry.disabled_by is None
            and entry.source != SOURCE_IGNORE
        ]

    @staticmethod
    def _coordinator(entry: Any) -> Any:
        if entry.state is not ConfigEntryState.LOADED:
            return None
        return getattr(getattr(entry, "runtime_data", None), "coordinator", None)

    def _gateways(self) -> set[str]:
        from .topology_mesh import _GATEWAY_MEMORY, _resolve_router_roles

        known = [
            (e.entry_id, str(e.data.get(CONF_HOST, "")), c.data)
            for e in self._entries()
            if (c := self._coordinator(e)) is not None and c.data is not None
        ]
        roles = _resolve_router_roles(known, _GATEWAY_MEMORY)
        return {entry_id for entry_id, role in roles.items() if role == "gateway"}

    async def _async_read_one(self, entry: Any) -> _Kept:
        """One router; SSH first, else what ubus gives without it."""
        coordinator = self._coordinator(entry)
        if coordinator is None:
            return _Kept(time.monotonic(), self._clock(), "unreachable")
        api = entry.runtime_data.api
        try:
            output = await async_dhcp_command(api, shell.read_command())
            parts = shell.split_parts(output)
            if parts is not None and parts["hash"]:
                reading = model.parse_reading(
                    parts, parse_uci_show(parts["dhcp"], "dhcp")
                )
                return _Kept(time.monotonic(), self._clock(), "ok", reading)
        except Exception as err:  # noqa: BLE001 - by type only
            _LOGGER.debug("DHCP not read over SSH (%s)", type(err).__name__)
        try:
            config, dump = await async_read_dhcp_over_ubus(api)
        except Exception as err:  # noqa: BLE001 - by type only
            _LOGGER.debug("DHCP not read (%s)", type(err).__name__)
            up = coordinator.last_update_success is True
            state = "unreadable" if up else "unreachable"
            return _Kept(time.monotonic(), self._clock(), state)
        reading = self._from_poll(config, dump, coordinator.data)
        return _Kept(time.monotonic(), self._clock(), "limited", reading)

    @staticmethod
    def _from_poll(config: Any, dump: Any, data: Any) -> model.Reading:
        """Without SSH: the configuration, and the leases of the last poll."""
        leases = [
            f"{int(lease.get('expires') or 0)} {mac} {lease.get('ip')} "
            f"{lease.get('hostname') or '*'}"
            for mac, lease in (getattr(data, "dhcp_leases", None) or {}).items()
        ]
        return model.Reading(
            file_hash=None,
            unsaved=False,
            config={k: v for k, v in config.items() if isinstance(v, dict)},
            interfaces=model.interface_list(dump),
            links={},
            leases=model.parse_leases("\n".join(leases)),
            leases6={},
            neighbours=(),
            ranges=None,
            paused_on=frozenset(),
            running=None,
        )

    async def async_fleet(
        self, *, refresh: bool = False, only: str | None = None
    ) -> Fleet:
        """All routers; asks the ones whose answer is too old.

        ``only``: read this one again in any case, the others not at all.
        """
        async with self._lock:
            entries = self._entries()

            def due(entry_id: str) -> bool:
                if only is not None:
                    return entry_id == only
                if (kept := self._kept.get(entry_id)) is None:
                    return True
                if self.running:
                    return False  # the change reads what it needs
                keep = KEEP_S if kept.reading is not None else KEEP_FAILED_S
                return time.monotonic() - kept.at >= (
                    REFRESH_MIN_S if refresh else keep
                )

            todo = [e for e in entries if due(e.entry_id)]
            found = await asyncio.gather(*(self._async_read_one(e) for e in todo))
            for entry, kept in zip(todo, found, strict=True):
                self._kept[entry.entry_id] = kept
            ids = {e.entry_id for e in entries}
            self._kept = {k: v for k, v in self._kept.items() if k in ids}
            gateways = self._gateways()
            routers = [
                model.RouterInput(
                    e.entry_id,
                    e.title,
                    e.entry_id in gateways,
                    kept.reading if (kept := self._kept.get(e.entry_id)) else None,
                )
                for e in entries
            ]
        return Fleet(routers, model.group_networks(routers))

    # --- what the panel shows -------------------------------------------------------

    def _names(self, macs: set[str]) -> dict[str, dict[str, Any]]:
        """MAC -> name and manufacturer, as everywhere in the panel."""
        from .topology_mesh import _apply_ha_names

        hostnames: dict[str, str] = {}
        for entry in self._entries():
            data = getattr(self._coordinator(entry), "data", None)
            for client in getattr(data, "clients", None) or ():
                if client.get("mac") and client.get("hostname"):
                    hostnames.setdefault(
                        str(client["mac"]).upper(), str(client["hostname"])
                    )
        nodes = [{"type": "client", "attributes": {"mac": m}} for m in sorted(macs)]
        _apply_ha_names(self.hass, nodes, self._entries())
        return {
            a["mac"]: {
                "name": a.get("ha_name") or hostnames.get(a["mac"]),
                "manufacturer": a.get("ha_manufacturer") or lookup_vendor(a["mac"]),
            }
            for a in (n["attributes"] for n in nodes)
        }

    async def async_view(self, *, refresh: bool = False) -> dict[str, Any]:
        """Everything the panel shows (administrators only)."""
        fleet = await self.async_fleet(refresh=refresh)
        own = fleet.own()
        parts = [(w, model.devices_of(w, own)) for w in fleet.networks]
        names = self._names({d.mac for _, devices in parts for d in devices})
        outside = [
            {
                "router": r.entry_id,
                "title": r.title,
                "section": h.section,
                "ip": str(h.ip),
                "name": h.name,
                "macs": list(h.macs),
            }
            for r in fleet.routers
            for h in model.outside_reservations(r)
        ]
        return {
            "released": self._released(),
            "enabled": self.enabled and self._released(),
            "networks": [
                model.network_view(
                    w, devices, model.findings_of(w, devices, self._foreign), names
                )
                for w, devices in parts
            ],
            "outside": outside,
            "routers": [
                {
                    "router": r.entry_id,
                    "title": r.title,
                    "state": self._kept[r.entry_id].state,
                }
                for r in fleet.routers
                if r.entry_id in self._kept
            ],
            "read_at": min((k.time for k in self._kept.values()), default=None),
            "searched_at": self.searched_at,
            "run": self._run_view(),
        }

    def _run_view(self) -> dict[str, Any] | None:
        if self.run is None:
            return None
        view = asdict(self.run)
        edit = view.pop("edit")
        view["key"] = edit["key"]
        view["can_undo"] = self.run.state == DONE and not self.run.undone
        return view

    async def async_fixed_address(self, mac: str) -> dict[str, Any]:
        """Does this device always get the same address? For other modules."""
        key = str(mac).upper().replace("-", ":")
        fleet = await self.async_fleet()
        home = model.home_of(fleet.networks, key)
        if home is None:
            return {"state": "unknown", "ip": None}
        network, _ = home
        device = next(
            d
            for d in model.devices_of(network, fleet.own())
            if key in (d.host.macs if d.host else (d.mac,))
        )
        if device.reserved is not None:
            return {"state": "fixed", "ip": str(device.reserved)}
        ip = str(device.ip) if device.ip else None
        if not network.servers:
            return {"state": "outside", "ip": ip}
        return {"state": "self" if device.kind != model.LEASE else "changes", "ip": ip}

    # --- who else hands out addresses ---------------------------------------------------

    async def async_search(self) -> None:
        """Ask in every network; the answers are findings of :meth:`async_view`."""
        if self.running or self._searching:
            raise DhcpError("busy")
        self._searching = True
        try:
            fleet = await self.async_fleet()
            nets = [
                n.main for n in fleet.networks if n.main.reading.file_hash is not None
            ]
            answers = await asyncio.gather(
                *(self._async_who_serves(n) for n in nets), return_exceptions=True
            )
            for net, answer in zip(nets, answers, strict=True):
                if isinstance(answer, BaseException):
                    continue
                self._note_foreign(net, answer)
            if nets and all(isinstance(a, BaseException) for a in answers):
                raise DhcpError("no_answer")
            self.searched_at = self._clock()
        finally:
            self._searching = False

    def _note_foreign(self, net: model.RouterNet, ip: str | None) -> None:
        key = (net.router.entry_id, net.interface)
        if ip:
            self._foreign[key] = ip
        else:
            self._foreign.pop(key, None)

    async def _async_who_serves(self, net: model.RouterNet) -> str | None:
        """The server that answers a request sent by this router, or None."""
        command = shell.search_command(net.device, give_back=net.proto == "static")
        reply = await self._async_ask(net.router.entry_id, command, changes=False)
        if "error" in reply or "ok" not in reply:
            raise _StopRun(reply.get("error", "no_answer"))
        try:
            return str(IPv4Address(reply.get("server", "")))
        except ValueError:
            return None

    # --- preview and start ---------------------------------------------------------------

    def _check_ready(self) -> None:
        if not self._released():
            raise DhcpError("not_released")
        if not self.enabled:
            raise DhcpError("switched_off")
        if self.running or self._searching:
            raise DhcpError("busy")
        if self._others_at_work():
            raise DhcpError("others_at_work")

    def _others_at_work(self) -> bool:
        """A router update is writing."""
        from .firmware_engine import DATA_KEY as FIRMWARE_KEY

        update = getattr(self.hass.data.get(FIRMWARE_KEY), "run", None)
        return getattr(update, "state", None) == "running"

    def _plan(self, fleet: Fleet, change: Mapping[str, Any]) -> model.Plan:
        try:
            return model.plan_change(fleet.networks, change, self._foreign)
        except model.ChangeRefused as err:
            raise DhcpError(err.reason) from None

    async def async_preview(self, change: Mapping[str, Any]) -> dict[str, Any]:
        """What the change would do. Reads the router again, changes nothing.

        Also while the switch is off: looking is free.
        """
        if self.running:
            raise DhcpError("busy")
        fleet = await self.async_fleet()
        plan = self._plan(fleet, change)
        fleet = await self.async_fleet(only=plan.entry_id)
        plan = self._plan(fleet, change)
        router = next(r for r in fleet.routers if r.entry_id == plan.entry_id)
        assert router.reading is not None
        return {
            "router": router.entry_id,
            "title": router.title,
            "lines": [list(line) for line in plan.lines],
            "warnings": [dict(w) for w in plan.warnings],
            "confirm": plan.confirm,
            "hash": router.reading.file_hash,
        }

    async def async_start(
        self,
        change: Mapping[str, Any],
        file_hash: str,
        *,
        confirmed: bool = False,
        user_id: str | None = None,
    ) -> None:
        """Begin in the background; :meth:`async_view` shows how it goes.

        ``file_hash``: the one of the preview the person said yes to.

        Raises:
            DhcpError: not released, switched off, busy, or refused.
        """
        self._check_ready()
        plan = self._plan(await self.async_fleet(), change)
        self._check_ready()  # nobody else began while the routers were asked
        if plan.confirm and not confirmed:
            raise DhcpError("needs_confirm")
        self._begin(plan, str(change.get("kind")), file_hash, change, user_id)

    async def async_undo(self, user_id: str | None = None) -> None:
        """Take the last finished change back, checked and watched like any."""
        self._check_ready()
        run = self.run
        if run is None or run.state != DONE or run.undone:
            raise DhcpError("nothing_to_undo")
        plan = self._back_plan(run.entry_id, model.Edit(**run.edit), run.lines)
        self._begin(plan, "undo", None, None, user_id)

    @staticmethod
    def _back_plan(entry_id: str, edit: model.Edit, lines: list[Any]) -> model.Plan:
        back = tuple((what, new, old) for what, old, new in lines)
        interface = edit.key if edit.type == "dhcp" else ""
        return model.Plan(entry_id, interface, edit.reversed(), back)

    def _begin(
        self,
        plan: model.Plan,
        kind: str,
        file_hash: str | None,
        change: Mapping[str, Any] | None,
        user_id: str | None,
    ) -> asyncio.Task[Any]:
        if not router_released(plan.entry_id, plan.edit.type):
            raise DhcpError("not_released")
        title = next(
            (e.title for e in self._entries() if e.entry_id == plan.entry_id), ""
        )
        run = self.run = Run(
            plan.entry_id,
            title,
            kind,
            [list(line) for line in plan.lines],
            plan.edit.to_dict(),
            self._clock(),
        )
        return self.hass.async_create_background_task(
            self._async_run(run, plan, file_hash, change, Context(user_id=user_id)),
            f"{DOMAIN} DHCP change",
        )

    async def async_dismiss(self) -> None:
        """Forget the result once it was read."""
        if self.running:
            raise DhcpError("busy")
        self.run = None
        await self._async_save()

    # --- the run ----------------------------------------------------------------------------

    async def _async_run(
        self,
        run: Run,
        plan: model.Plan,
        file_hash: str | None,
        change: Mapping[str, Any] | None,
        context: Context,
    ) -> None:
        state = FAILED
        try:
            await self._async_save()
            state = await self._async_change(run, plan, file_hash, change, context)
        except _StopRun as err:
            run.reason = err.reason
        except HomeAssistantError:  # Self-Healing works on this router
            run.reason = "repair_running"
        except Exception as err:  # noqa: BLE001 - by type only, never the text
            _LOGGER.warning("DHCP change failed (%s)", type(err).__name__)
            run.reason = "internal"
            if run.phase != CHECKING:  # nobody confirms: it goes back by itself
                state = UNCLEAR if run.phase == SAVING else REVERTED
        with contextlib.suppress(Exception):
            await self.async_fleet(only=run.entry_id)
        if run.kind == "undo" and state == DONE:
            run.undone = True
        await self._async_finish(run, state)

    async def _async_finish(self, run: Run, state: str) -> None:
        run.state, run.finished_at = state, self._clock()
        await self._async_save()

    async def _async_phase(self, run: Run, phase: str) -> None:
        run.phase = phase
        await self._async_save()

    def _find(
        self, fleet: Fleet, plan: model.Plan
    ) -> tuple[model.Reading, model.Network | None, model.RouterNet | None]:
        for router in fleet.routers:
            if router.entry_id == plan.entry_id and router.reading is not None:
                for network in fleet.networks:
                    for net in network.nets:
                        if (net.router.entry_id, net.interface) == (
                            plan.entry_id,
                            plan.interface,
                        ):
                            return router.reading, network, net
                return router.reading, None, None
        raise _StopRun("no_answer")

    async def _async_change(
        self,
        run: Run,
        plan: model.Plan,
        file_hash: str | None,
        change: Mapping[str, Any] | None,
        context: Context,
    ) -> str:
        """The whole change; the final state. ``_StopRun``: nothing changed."""
        fleet = await self.async_fleet(only=plan.entry_id)
        reading, network, net = self._find(fleet, plan)
        if reading.file_hash is None:
            raise _StopRun("no_answer")
        if file_hash is not None and reading.file_hash != file_hash:
            raise _StopRun("config_changed")
        try:
            if change is not None:
                plan = model.plan_change(fleet.networks, change, self._foreign)
            model.check_writable(reading)
            edit = model.current_edit(reading, plan.edit)
        except model.ChangeRefused as err:
            raise _StopRun(err.reason) from None
        run.edit = edit.to_dict()
        steps = model.steps_of(edit, reading)
        if not steps:
            raise _StopRun("nothing_to_do")

        witness: model.RouterNet | None = None
        expect: str | None = None
        if edit.type == "dhcp" and network is not None and net is not None:
            turns_on = not net.active and self._is_on(edit.after)
            if turns_on:
                stranger = await self._async_who_serves(net)
                self._note_foreign(net, stranger)
                if stranger:
                    raise _StopRun("other_server")
            witness, expect = await self._async_witness(network, net, edit, turns_on)

        async with async_manual_action(
            self.hass, run.entry_id, ManualAction.DHCP_CHANGE, "dnsmasq", context
        ) as outcome:
            state = FAILED
            try:
                state = await self._async_locked(
                    run, edit, reading.file_hash, steps, net, witness, expect
                )
            finally:
                outcome.report(state == DONE)
            if state in (DONE, UNCLEAR):
                self._note_change(outcome, run, edit)
        return state

    @staticmethod
    def _is_on(options: Mapping[str, Any] | None) -> bool:
        return (
            options is not None
            and str(options.get("ignore", "0")) not in ("1", "true", "yes", "on")
            and options.get("dhcpv4") != "disabled"
        )

    async def _async_witness(
        self,
        network: model.Network,
        net: model.RouterNet,
        edit: model.Edit,
        turns_on: bool,
    ) -> tuple[model.RouterNet | None, str | None]:
        """Another router in this network that can ask for an address.

        Returns it with the server that has to answer afterwards ("" for "not
        this one"). None when nobody can ask, or the answer said nothing
        useful before the change: then there is nothing to compare with.
        """
        address = str(net.address)
        for other in network.nets:
            if other is net or other.reading.file_hash is None:
                continue
            if not model.sees(other, net):
                continue
            try:
                before = await self._async_who_serves(other)
            except _StopRun:
                continue
            if turns_on:
                return other, address
            if before != address:
                continue
            return other, address if self._is_on(edit.after) else ""
        return None, None

    async def _async_locked(
        self,
        run: Run,
        edit: model.Edit,
        file_hash: str,
        steps: list[shell.Step],
        net: model.RouterNet | None,
        witness: model.RouterNet | None,
        expect: str | None,
    ) -> str:
        """Set, look, save; with the repair lock of the router held."""
        await self._async_phase(run, APPLYING)
        began = time.monotonic()
        await self._async_apply(run.entry_id, file_hash, shell.steps_input(steps))
        try:
            await self._async_wait_up(run.entry_id, began)
            await self._async_phase(run, VERIFYING)
            if edit.type == "dhcp" and net is not None:
                await self._async_look(run, edit, net)
            if witness is not None:
                run.asked_through = witness.router.title
                answer = await self._async_who_serves(witness)
                good = (
                    answer != str(net.address)
                    if expect == "" and net
                    else (answer == expect)
                )
                if not good:
                    raise _StopRun("no_address")
            await self._async_phase(run, SAVING)
            await self._async_confirm(run.entry_id, began)
        except _StopRun as err:
            run.reason = err.reason
            await self._async_phase(run, GOING_BACK)
            with contextlib.suppress(_StopRun):
                await self._async_ask(run.entry_id, shell.cancel_command())
            return await self._async_settle(run, began)
        return DONE

    async def _async_apply(self, entry_id: str, file_hash: str, data: bytes) -> None:
        """Set it. A lost answer is looked up: it may run already."""
        command = shell.apply_command(file_hash, self.timing.window)
        try:
            reply = await self._async_ask(entry_id, command, data)
        except _StopRun:
            await asyncio.sleep(self.timing.retry)
            reply = await self._async_ask(entry_id, shell.status_command())
            if reply.get("state") != shell.STATE_APPLIED:
                raise _StopRun("no_answer") from None
            return
        if "error" in reply or "ok" not in reply:
            raise _StopRun(reply.get("error", "no_answer"))

    async def _async_wait_up(self, entry_id: str, began: float) -> None:
        """Until the service runs with the new values."""
        while time.monotonic() - began < self.timing.up:
            await asyncio.sleep(self.timing.poll)
            try:
                reply = await self._async_ask(entry_id, shell.status_command())
            except _StopRun:
                continue  # the network may blink while the service starts
            if reply.get("state") != shell.STATE_APPLIED or reply.get("up") == "no":
                raise _StopRun("service_failed")
            if reply.get("up") == "yes":
                return
        raise _StopRun("not_confirmed")

    async def _async_look(
        self, run: Run, edit: model.Edit, net: model.RouterNet
    ) -> None:
        """The router really hands out the range that was asked for."""
        fleet = await self.async_fleet(only=run.entry_id)
        now = next(
            (
                n
                for w in fleet.networks
                for n in w.nets
                if (n.router.entry_id, n.interface) == (run.entry_id, net.interface)
            ),
            None,
        )
        if now is None:
            raise _StopRun("not_confirmed")
        if now.serves is not self._is_on(edit.after):
            raise _StopRun("not_serving")
        if now.serves and edit.after is not None:
            wanted = model.span(net.subnet, edit.after)
            if (now.first, now.last) != wanted:
                raise _StopRun("not_serving")

    async def _async_confirm(self, entry_id: str, began: float) -> None:
        """Save, again and again until it is too late."""
        end = began + self.timing.window
        while time.monotonic() < end:
            with contextlib.suppress(_StopRun):
                reply = await self._async_ask(entry_id, shell.confirm_command())
                if "ok" in reply and "error" not in reply:
                    return
                if "error" in reply:
                    break
            await asyncio.sleep(self.timing.retry)
        raise _StopRun("not_saved")

    async def _async_settle(self, run: Run, began: float) -> str:
        """Wait until the router says where it stands; the final state."""
        end = began + self.timing.window + self.timing.settle
        while time.monotonic() < end:
            with contextlib.suppress(_StopRun):
                reply = await self._async_ask(run.entry_id, shell.status_command())
                state = reply.get("state")
                if state == shell.STATE_CONFIRMED:
                    run.reason = None
                    return DONE
                if state in (shell.STATE_REVERTED, shell.STATE_NONE):
                    return REVERTED
            await asyncio.sleep(self.timing.poll)
        return UNCLEAR

    # --- router --------------------------------------------------------------------------------

    async def _async_ask(
        self,
        entry_id: str,
        command: str,
        data: bytes | None = None,
        *,
        changes: bool = True,
    ) -> dict[str, str]:
        if changes and not router_released(entry_id):
            raise _StopRun("not_released")
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.state is not ConfigEntryState.LOADED:
            raise _StopRun("no_answer")
        try:
            output = await async_dhcp_command(entry.runtime_data.api, command, data)
        except OpenWrtAuthError:
            raise _StopRun("login_refused") from None
        except Exception as err:  # noqa: BLE001 - type only
            _LOGGER.debug("DHCP: no answer (%s)", type(err).__name__)
            raise _StopRun("no_answer") from None
        reply = shell.parse_output(output)
        if not reply:  # no shell of a router, or cut off
            raise _StopRun("no_answer")
        return reply

    # --- the list of changes ------------------------------------------------------------------------

    def _change_name(self, edit: model.Edit) -> str:
        """The device as the panel calls it, or the network."""
        if edit.type != "host":
            return edit.key
        known = self._names({edit.key}).get(edit.key, {}).get("name")
        return str(known or (edit.after or edit.before or {}).get("name") or edit.key)

    def _note_change(self, outcome: Any, run: Run, edit: model.Edit) -> None:
        """Tell the list of changes (change_log), where it is installed."""
        with contextlib.suppress(Exception):
            from .change_log import Change  # type: ignore[import-not-found]

            outcome.note(
                Change(
                    kind=CHANGE_KINDS[edit.type],
                    ref=f"{run.entry_id}|{edit.type}|{edit.key}",
                    name=self._change_name(edit),
                    before=model.plain(edit.before),
                    after=model.plain(edit.after),
                )
            )

    async def async_section(self, ref: str) -> dict[str, Any] | None:
        """Today's value of a noted change, in the form it was noted in."""
        entry_id, kind, key = ref.split("|", 2)
        fleet = await self.async_fleet()
        reading = next(
            (r.reading for r in fleet.routers if r.entry_id == entry_id), None
        )
        if reading is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="dhcp_not_changed"
            )
        return model.plain(model.find_section(reading, kind, key)[1])

    async def async_put_back(
        self, ref: str, before: Any, after: Any, context: Context | None
    ) -> None:
        """Take a noted change back and wait for the end.

        Raises:
            HomeAssistantError: it was not possible; the router is as before.
        """
        entry_id, kind, key = ref.split("|", 2)
        plan = self._back_plan(entry_id, model.Edit(kind, key, None, before, after), [])
        user_id = None if context is None else context.user_id
        try:
            self._check_ready()
            task = self._begin(plan, "undo", None, None, user_id)
        except DhcpError as err:
            _LOGGER.debug("DHCP change not taken back (%s)", err.reason)
        else:
            # whoever waits may give up; the change on the router goes on
            await asyncio.shield(task)
            if self.run is not None and self.run.state == DONE:
                return
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="dhcp_not_changed"
        )


CHANGE_KINDS: Final = {"host": "dhcp.fixed", "dhcp": "dhcp.range"}


@callback
def async_get_dhcp(hass: HomeAssistant) -> Dhcp | None:
    """The one instance, or None before the setup."""
    found = hass.data.get(DATA_KEY)
    return found if isinstance(found, Dhcp) else None


async def async_fixed_address(hass: HomeAssistant, mac: str) -> dict[str, Any]:
    """Does this device always get the same address? For other modules.

    ``state``: ``fixed`` (``ip`` is the reserved address, the device may have
    another one right now), ``changes`` (given out for a while), ``self`` (set
    on the device itself), ``outside`` (none of our routers hands out addresses
    there) or ``unknown``.
    """
    engine = async_get_dhcp(hass)
    if engine is None:
        return {"state": "unknown", "ip": None}
    return await engine.async_fixed_address(mac)


def _register_undo(hass: HomeAssistant, engine: Dhcp) -> None:
    """Offer the way back to the list of changes, where it is installed."""
    try:
        from .change_log import async_register_undo  # type: ignore[import-not-found]
    except ImportError:
        return

    async def state(_hass: HomeAssistant, change: Any) -> Any:
        return await engine.async_section(change.ref)

    async def undo(_hass: HomeAssistant, change: Any, context: Context) -> None:
        await engine.async_put_back(change.ref, change.before, change.after, context)

    for kind in CHANGE_KINDS.values():
        async_register_undo(hass, kind, state=state, undo=undo)


async def async_setup_dhcp(hass: HomeAssistant) -> None:
    """Create it once per Home Assistant instance."""
    if DATA_KEY in hass.data:
        return
    engine = hass.data[DATA_KEY] = Dhcp(hass)
    await engine.async_load()
    _register_undo(hass, engine)
