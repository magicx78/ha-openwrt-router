"""What was changed on the network, and the way back (docs/changes.md).

Every router write of this integration runs through
:func:`heal_guard.async_manual_action`. The writer tells it what it changes
with ``outcome.note(Change(...))``; this module keeps the list and takes single
changes back. A write without a note is listed, too, as one that cannot be
taken back.

A change is taken back by the module that made it: it registers, per ``kind``,
how to read today's value and how to put the old one back
(:func:`async_register_undo`), with its own checks. Here is decided only
whether that makes sense: today's value is still the one the change left, and
nothing newer changed the same thing.

Never a password or key: a value that looks like one is dropped, and the change
then counts as one that cannot be taken back. No router is asked to show the
list.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, field, fields, replace
from typing import Any, Final
from uuid import uuid4

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from .const import DOMAIN, RADIO_KEY_NETWORK_ENABLED, RADIO_KEY_RADIO_OFF

_LOGGER = logging.getLogger(__name__)

DATA_KEY: Final = f"{DOMAIN}_changes"
STORE_KEY: Final = f"{DOMAIN}.changes"
STORE_VERSION: Final = 1

KEEP: Final = 400
# Of these at most so many by themselves (night rest, channel choice), so the
# nightly routine never pushes out what a person did.
KEEP_AUTOMATIC: Final = 150
KEEP_S: Final = 180 * 24 * 3600.0
# So long after a write the router's last poll may still show the old value.
FRESH_S: Final = 90.0
UNDO_TIMEOUT_S: Final = 180.0

ORIGIN_USER: Final = "user"
ORIGIN_AUTOMATION: Final = "automation"
ORIGIN_SYSTEM: Final = "system"
ORIGIN_NIGHT_REST: Final = "night_rest"
ORIGIN_MASTER: Final = "master"  # passed on from the master router
ORIGIN_TUNING: Final = "tuning"
AUTOMATIC: Final = frozenset({ORIGIN_NIGHT_REST, ORIGIN_TUNING})

# Status of one row
UNDOABLE: Final = "undoable"
BACK: Final = "back"  # today it is as before the change
SUPERSEDED: Final = "superseded"  # the same thing was changed again later
CHANGED: Final = "changed"  # different today, not from here
OFFLINE: Final = "offline"  # the router is not there right now
UNKNOWN: Final = "unknown"  # nobody can say what is true today
FINAL: Final = "final"  # there is no way back

# When the parts of one row differ, the first of these counts.
_ORDER: Final = (UNDOABLE, OFFLINE, UNKNOWN, CHANGED, SUPERSEDED, FINAL, BACK)


class ChangeUnknownError(Exception):
    """Today's value cannot be told."""


class ChangeError(HomeAssistantError):
    """A refused way back; ``code`` is fixed, never router data."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class Change:
    """What a writer says about its write.

    ``ref`` names the changed thing on its router and stays the same as long as
    it exists. ``before`` and ``after`` are small JSON values in the form the
    registered ``state`` returns; None means "did not exist". ``final``: there
    is no way back, whatever the values say.
    """

    kind: str
    ref: str
    name: str = ""
    before: Any = None
    after: Any = None
    detail: Mapping[str, Any] = field(default_factory=dict)
    origin: str | None = None
    group: str | None = None
    final: bool = False


@dataclass(slots=True)
class Item:
    """One stored change of one router."""

    id: str
    ts: float
    entry_id: str
    action: str
    kind: str
    ref: str
    name: str
    group: str
    origin: str
    before: Any = None
    after: Any = None
    detail: dict[str, Any] = field(default_factory=dict)
    user_id: str | None = None
    ok: bool = True
    final: bool = False
    undo_of: str | None = None

    @property
    def key(self) -> tuple[str, str, str]:
        """The changed thing."""
        return (self.entry_id, self.kind, self.ref)


type StateReader = Callable[[HomeAssistant, Item], Awaitable[Any]]
type Undo = Callable[[HomeAssistant, Item, Context], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class _Handler:
    state: StateReader
    undo: Undo
    confirm: Callable[[Item], bool]
    asks_router: bool


def _is_true(_item: Item) -> bool:
    return True


def _secret(value: Any) -> bool:
    """A password or key anywhere in ``value``."""
    from .core_masking import is_secret_key, looks_like_key_material

    if isinstance(value, Mapping):
        return any(is_secret_key(k) or _secret(v) for k, v in value.items())
    if isinstance(value, list | tuple):
        return any(_secret(v) for v in value)
    return isinstance(value, str) and looks_like_key_material(value)


def _origin(context: Context | None) -> str:
    if context is None:
        return ORIGIN_SYSTEM
    if context.user_id:
        return ORIGIN_USER
    return ORIGIN_AUTOMATION if context.parent_id else ORIGIN_SYSTEM


def _item_from(raw: Any) -> Item | None:
    """A stored change; None when it is not one."""
    if not isinstance(raw, Mapping):
        return None
    known = {f.name for f in fields(Item)}
    try:
        item = Item(**{k: v for k, v in raw.items() if k in known})
    except TypeError:
        return None
    texts = (item.id, item.entry_id, item.action, item.kind, item.ref)
    texts += (item.name, item.group, item.origin)
    if (
        not all(isinstance(t, str) for t in texts)
        or isinstance(item.ts, bool)
        or not isinstance(item.ts, int | float)
        or not isinstance(item.detail, dict)
    ):
        return None
    return item


class ChangeLog:
    """The list of one Home Assistant."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        store: Any = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.hass = hass
        self._store = store or Store(hass, STORE_VERSION, STORE_KEY)
        self._clock = clock
        self.items: list[Item] = []  # oldest first
        self._handlers: dict[str, _Handler] = {}
        self._undoing: dict[str, str] = {}  # context id -> group taken back
        self._lock = asyncio.Lock()

    async def async_load(self) -> None:
        """Read the store; what was noted before that stays."""
        raw = await self._store.async_load()
        stored = raw.get("items") if isinstance(raw, Mapping) else None
        found = [_item_from(i) for i in stored] if isinstance(stored, list) else []
        self.items = [i for i in found if i is not None] + self.items

    def _save(self) -> None:
        self._store.async_delay_save(
            lambda: {"items": [asdict(i) for i in self.items]}, 1.0
        )

    # --- writing it down -------------------------------------------------------------

    @callback
    def record(
        self,
        entry_id: str,
        action: str,
        change: Change | None,
        context: Context | None,
        *,
        ok: bool = True,
        target: str = "",
    ) -> Item | None:
        """Keep one write; None when there is nothing to keep."""
        now = self._clock()
        if change is None:
            if not ok:
                return None  # nothing known to have changed
            change = Change(kind=action, ref=target, name=target, final=True)
        elif not change.final and change.before == change.after:
            change = self._fresh_before(entry_id, change, now)
            if change.before == change.after:
                return None
        origin = change.origin or _origin(context)
        if not ok and origin in AUTOMATIC:
            return None  # tried again by itself
        before, after, detail = change.before, change.after, dict(change.detail)
        final = change.final
        if _secret(before) or _secret(after) or _secret(detail):
            _LOGGER.warning("A change of kind %s held a secret, dropped", change.kind)
            before, after, detail, final = None, None, {}, True
        together = change.group or (context.id if context else uuid4().hex)
        item = Item(
            id=uuid4().hex,
            ts=now,
            entry_id=entry_id,
            action=action,
            kind=change.kind,
            ref=change.ref,
            name=change.name,
            group="",
            origin=origin,
            before=before,
            after=after,
            detail=detail,
            user_id=context.user_id if context else None,
            ok=ok,
            final=final,
            undo_of=self._undoing.get(context.id) if context else None,
        )
        # One press on several routers: the same name, the same new value (or a
        # group its module named). The same thing twice is never one row.
        item.group = item.id
        for other in reversed(self.items[-60:]):
            if (
                other.detail.get("_with") == together
                and other.kind == item.kind
                and other.action == item.action
                and other.name == item.name
                and (other.after == item.after or change.group)
                and other.key != item.key
            ):
                item.group = other.group
                break
        item.detail["_with"] = together
        last = self._newest(item.key)
        if (
            last is not None
            and not last.ok
            and last.after == item.after
            and last.before == item.before
        ):
            self.items.remove(last)  # the same press, tried again
        self.items.append(item)
        self._trim(now)
        self._save()
        return item

    def _fresh_before(self, entry_id: str, change: Change, now: float) -> Change:
        """Off and on again within one poll is not "on while on".

        A switch knows its value from the last poll; right after a write, the
        value of that write is the true one.
        """
        last = self._newest((entry_id, change.kind, change.ref))
        if (
            last is None
            or not last.ok
            or now - last.ts >= FRESH_S
            or not isinstance(change.before, bool)
            or not isinstance(last.after, bool)
        ):
            return change
        return replace(change, before=last.after)

    def _trim(self, now: float) -> None:
        self.items = [i for i in self.items if now - i.ts <= KEEP_S]
        automatic = [i for i in self.items if i.origin in AUTOMATIC]
        drop = {i.id for i in automatic[: max(0, len(automatic) - KEEP_AUTOMATIC)]}
        self.items = [i for i in self.items if i.id not in drop][-KEEP:]

    @callback
    def forget_router(self, entry_id: str) -> None:
        """A deleted router takes its changes with it."""
        self.items = [i for i in self.items if i.entry_id != entry_id]
        self._save()

    @callback
    def recent(self, *, kind: str | None = None) -> list[Item]:
        """The changes of one kind, newest first."""
        return [i for i in reversed(self.items) if kind in (None, i.kind)]

    # --- the way back ---------------------------------------------------------------

    @callback
    def register(self, kind: str, handler: _Handler) -> None:
        """How changes of this kind are taken back."""
        self._handlers[kind] = handler

    def _newest(self, key: tuple[str, str, str]) -> Item | None:
        return next((i for i in reversed(self.items) if i.key == key), None)

    def _entry(self, entry_id: str) -> Any:
        entry = self.hass.config_entries.async_get_entry(entry_id)
        return entry if entry is not None and entry.domain == DOMAIN else None

    async def _status(self, item: Item, *, ask: bool) -> str:
        """What is true today; ``ask``: the router may be asked for it."""
        handler = self._handlers.get(item.kind)
        if item.final:
            return FINAL
        newest = self._newest(item.key) or item
        entry = self._entry(item.entry_id)
        if entry is None or entry.state is not ConfigEntryState.LOADED:
            return OFFLINE
        if handler is None:
            return UNKNOWN
        fresh = newest.ok and self._clock() - newest.ts < FRESH_S
        if fresh or (handler.asks_router and not ask):
            today = newest.after if newest.ok else item.before
        else:
            try:
                today = await handler.state(self.hass, item)
            except ChangeUnknownError:
                return UNKNOWN
            except Exception as err:  # noqa: BLE001 - no answer is no value
                _LOGGER.debug("Change: no state (%s)", type(err).__name__)
                return UNKNOWN
        if today == item.before:
            return BACK
        if newest is item:
            return UNDOABLE if today == item.after else CHANGED
        if today == item.after and newest.undo_of is not None:
            # What came later was taken back: this one is the next in line.
            last = next(
                (
                    i
                    for i in reversed(self.items)
                    if i.key == item.key and i.undo_of is None and i.after == today
                ),
                None,
            )
            if last is item:
                return UNDOABLE
        return SUPERSEDED

    def _own(self, items: Iterable[Item]) -> list[Item]:
        """The parts to act on: the master router passes its change on itself."""
        items = list(items)
        return [i for i in items if i.origin != ORIGIN_MASTER] or items

    def _group(self, group: str) -> list[Item]:
        return [i for i in self.items if i.group == group]

    async def _group_status(self, items: list[Item], *, ask: bool = False) -> str:
        found = {await self._status(i, ask=ask) for i in self._own(items)}
        return next(s for s in _ORDER if s in found)

    def _confirm(self, items: list[Item]) -> bool:
        return any(
            handler.confirm(i)
            for i in self._own(items)
            if (handler := self._handlers.get(i.kind)) is not None
        )

    async def async_rows(self) -> list[dict[str, Any]]:
        """The list for the panel, newest first; no router call."""
        groups: dict[str, list[Item]] = {}
        for item in self.items:
            # the group with the newest change comes last
            groups[item.group] = [*groups.pop(item.group, []), item]
        undone: dict[str, Item] = {}
        for item in self.items:
            if item.undo_of is not None and item.ok:
                undone[item.undo_of] = item
        names: dict[str, str | None] = {}
        rows = []
        status = {g: await self._group_status(items) for g, items in groups.items()}
        for group, items in groups.items():
            first = self._own(items)[0]
            if first.user_id and first.user_id not in names:
                user = await self.hass.auth.async_get_user(first.user_id)
                names[first.user_id] = getattr(user, "name", None)
            back = undone.get(group)
            redo = back is not None and status.get(back.group) == UNDOABLE
            rows.append(
                {
                    "id": group,
                    "ts": max(i.ts for i in items),
                    "action": first.action,
                    "kind": first.kind,
                    "name": first.name,
                    "before": first.before,
                    "after": first.after,
                    "detail": {k: v for k, v in first.detail.items() if k != "_with"},
                    "bands": sorted(
                        {str(b) for i in items if (b := i.detail.get("band"))}
                    ),
                    "routers": sorted({self._title(i.entry_id) for i in items}),
                    "refs": sorted({i.ref for i in items if i.ref}),
                    "origin": first.origin,
                    "user": names.get(first.user_id or ""),
                    "ok": all(i.ok for i in items),
                    "status": status[group],
                    "confirm": self._confirm(items),
                    "undo_of": first.undo_of,
                    "undone_at": back.ts if back and status[group] == BACK else None,
                    "redo": back.group if back and redo else None,
                    "redo_confirm": bool(
                        back and redo and self._confirm(groups[back.group])
                    ),
                }
            )
        return rows[::-1]

    def _title(self, entry_id: str) -> str:
        entry = self._entry(entry_id)
        return entry_id if entry is None else str(entry.title)

    async def async_undo(
        self, group: str, context: Context, *, confirmed: bool = False
    ) -> None:
        """Take one row back.

        Raises:
            ChangeError: nothing was done; the code says why.
            HomeAssistantError: the writing module refused or the router did
                not do it (its own translation key).
        """
        if self._lock.locked():
            raise ChangeError("busy")
        async with self._lock:
            items = self._own(self._group(group))
            if not items:
                raise ChangeError("not_found")
            found = [(i, await self._status(i, ask=True)) for i in items]
            todo = [i for i, status in found if status == UNDOABLE]
            if not todo:
                states = {status for _, status in found}
                raise ChangeError(f"is_{next(s for s in _ORDER if s in states)}")
            if not confirmed and self._confirm(todo):
                raise ChangeError("confirm_required")
            self._undoing[context.id] = group
            try:
                async with asyncio.timeout(UNDO_TIMEOUT_S):
                    for item in reversed(todo):
                        await self._handlers[item.kind].undo(self.hass, item, context)
            except TimeoutError as err:
                raise ChangeError("no_answer") from err
            finally:
                # A master router passes the change on a moment later, with the
                # same context: remember it a while.
                self._forget_undoing()

    def takes_back(self, context: Context | None) -> bool:
        """This write belongs to a change somebody takes back right now."""
        return context is not None and context.id in self._undoing

    def _forget_undoing(self) -> None:
        for old in list(self._undoing)[:-20]:
            del self._undoing[old]


# --- for the modules that write -----------------------------------------------------


@callback
def async_get_changes(hass: HomeAssistant | None) -> ChangeLog | None:
    """The list, or None before the setup."""
    data = getattr(hass, "data", None)
    found = data.get(DATA_KEY) if isinstance(data, dict) else None
    return found if isinstance(found, ChangeLog) else None


@callback
def async_record_change(
    hass: HomeAssistant | None,
    entry_id: str,
    action: str,
    change: Change | None,
    context: Context | None = None,
    *,
    ok: bool = True,
    target: str = "",
) -> None:
    """Keep one write that did not run through the guard; never raises."""
    if (log := async_get_changes(hass)) is None:
        return
    try:
        log.record(entry_id, str(action), change, context, ok=ok, target=target)
    except Exception as err:  # noqa: BLE001 - the write is done
        _LOGGER.warning("A change was not written down (%s)", type(err).__name__)


@callback
def async_register_undo(
    hass: HomeAssistant,
    kind: str,
    *,
    state: StateReader,
    undo: Undo,
    confirm: Callable[[Item], bool] = _is_true,
    asks_router: bool = True,
) -> None:
    """Say how changes of ``kind`` are read and taken back.

    ``asks_router``: ``state`` needs a router call; then it runs only when
    somebody takes the change back, never for the list. ``confirm``: whether
    the panel asks once more before.
    """
    if (log := async_get_changes(hass)) is not None:
        log.register(kind, _Handler(state, undo, confirm, asks_router))


# --- everything that is a switch in Home Assistant ----------------------------------

KIND_WIFI: Final = "wifi"
KIND_SERVICE: Final = "service"
KIND_TUNNEL: Final = "tunnel"
KIND_ACCESS: Final = "vpn.access"  # one WireGuard access
KIND_DDNS: Final = "ddns"
KIND_PORT: Final = "port"
KIND_INTERNET: Final = "internet"

# Asked once more: what the way back switches off, or opens to the internet.
_CONFIRM_ON: Final = frozenset({KIND_TUNNEL, KIND_ACCESS, KIND_PORT})
_CONFIRM_OFF: Final = frozenset(
    {KIND_WIFI, KIND_SERVICE, KIND_TUNNEL, KIND_ACCESS, KIND_DDNS, KIND_INTERNET}
)


def wifi_uid(entry_id: str, section: str) -> str:
    """unique_id of a Wi-Fi switch (``switch.OpenWrtWifiSwitchEntity``)."""
    return f"{entry_id}_wifi_ssid_{section}"


def switched(kind: str, uid: str, name: str, on: bool, **more: Any) -> Change:
    """A switch (its unique_id) went on or off."""
    return Change(kind=kind, ref=uid, name=name, before=not on, after=on, **more)


def _switch_entity(hass: HomeAssistant, item: Item) -> str:
    from .remote_entities import switch_entity_id

    entity_id = switch_entity_id(hass, item.ref)
    if entity_id is None:
        raise ChangeUnknownError
    return entity_id


async def _switch_state(hass: HomeAssistant, item: Item) -> bool:
    state = hass.states.get(_switch_entity(hass, item))
    if state is None or state.state not in ("on", "off"):
        raise ChangeUnknownError
    attrs = getattr(state, "attributes", None) or {}
    if attrs.get(RADIO_KEY_RADIO_OFF):
        # a Wi-Fi network whose radio is off on the router: the switch says
        # "off", but the list is about the network's own setting
        return bool(attrs.get(RADIO_KEY_NETWORK_ENABLED))
    return bool(state.state == "on")


async def _switch_back(hass: HomeAssistant, item: Item, context: Context) -> None:
    """Through the entity: all its checks count here, too."""
    await hass.services.async_call(
        "switch",
        "turn_on" if item.before else "turn_off",
        {"entity_id": _switch_entity(hass, item)},
        blocking=True,
        context=context,
    )


def _switch_confirm(item: Item) -> bool:
    return item.kind in (_CONFIRM_ON if item.before else _CONFIRM_OFF)


async def async_setup_changes(hass: HomeAssistant) -> None:
    """Create the list and its routes once per Home Assistant."""
    if DATA_KEY in hass.data:
        return
    log = hass.data[DATA_KEY] = ChangeLog(hass)
    for kind in (
        KIND_WIFI,
        KIND_SERVICE,
        KIND_TUNNEL,
        KIND_ACCESS,
        KIND_DDNS,
        KIND_PORT,
        KIND_INTERNET,
    ):
        async_register_undo(
            hass,
            kind,
            state=_switch_state,
            undo=_switch_back,
            confirm=_switch_confirm,
            asks_router=False,
        )
    from .fw_engine import async_register_firewall_undo
    from .port_edit import async_register_port_undo
    from .vpn_devices import async_register_vpn_undo
    from .wifi_tune_engine import async_register_radio_undo

    async_register_firewall_undo(hass)
    async_register_vpn_undo(hass)
    async_register_port_undo(hass)
    async_register_radio_undo(hass)
    await log.async_load()
    from .change_views import async_register_change_views

    async_register_change_views(hass)


__all__ = [
    "Change",
    "ChangeError",
    "ChangeLog",
    "ChangeUnknownError",
    "Item",
    "async_get_changes",
    "async_record_change",
    "async_register_undo",
    "async_setup_changes",
    "switched",
    "wifi_uid",
]
