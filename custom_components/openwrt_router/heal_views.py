"""Self-Healing (Phase 7): the HTTP routes (C1 reading, C2-E writing).

Base ``/api/openwrt_router/enterprise/selfhealing/v1`` (versioned, design
§11). The GET routes of package C1 read only. Since C2-E the writing
routes (``WRITE_ROUTES``, all POST, see ``_WriteView``) set a router's mode
(Observe/Approval), ask for a preflight, approve one execution (with the
confirmation ``saved_config_is_running``), reject, cancel, escalate and
release a router's hold: administrators with a login session only, never
a long-lived access token, whatever the panel's setting; every call leaves
an audit entry. No service and no entity writes. Registered once per HA
instance when the engine first starts, so
with the module off from the start no route exists; switched off later the
routes answer 503 ``not_running`` and read nothing.

Rights, checked on the server in the order of the sister routes
(``tm_views``): every route needs a logged-in user (``requires_auth``: 401
from HA itself).

* ``overview``: administrators, and other users only while an entry opens
  the topology panel to all users (like the Time Machine timeline and the
  Security Center overview); a non-admin gets counts only (no router id,
  no action id, no hold detail; design §13 "masked short version").
* ``actions``, ``actions/{action_id}``, ``settings``, ``plans``:
  administrators only (403 for everyone else, also while the panel is open
  to all): they name routers, incidents, causes and the per-router modes,
  which is more than the existing enterprise read routes show non-admins.

Then 410 while the panel view is disabled (last entry unloaded), 503 while
no engine runs, a body is refused (a GET takes none; 4 KiB cap, ``read_body``
of the Security Center), and the strict query: known keys only, each once,
at most ``QUERY_VALUE_MAX`` characters, ids by their exact pattern, paging
bounded (``LIMIT_MAX``, ``OFFSET_MAX``); a 400 names field and reason,
never the input. Errors carry a fixed message and are logged by type and
place only. Router-supplied strings (incident type, cause code, component
names) are returned as JSON data and never interpreted. No route talks to a
router; ``plans`` calls the decision interface read-only and creates no
approval and no state.
"""

from __future__ import annotations

import logging
import math
import re
import time
from collections.abc import Callable, Mapping
from typing import Any, Final

from aiohttp import web
from homeassistant.components.http import (
    KEY_HASS,
    KEY_HASS_REFRESH_TOKEN_ID,
    KEY_HASS_USER,
    HomeAssistantView,
)
from homeassistant.const import CONF_HOST
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from . import heal_auto, heal_engine
from .const import DATA_SELF_HEALING_VIEWS_BOUND, DOMAIN
from .core_models import async_actor_from_context, is_sha256
from .device_lookup import device_for_entry
from .heal_engine import (
    OBSERVE_ACTION,
    SERVICE_RESTART,
    TOKEN_TYPE_NOT_ALLOWED,
    TOKEN_TYPE_SESSION,
    FlowResult,
    HealEngine,
    async_get_self_healing,
    count_by_state,
    open_count,
    self_healing_enabled,
)
from .heal_model import (
    _TOKEN_RE,
    NEIGHBOUR_TOKEN_RE,
    NEIGHBOURS_MAX,
    TERMINAL_STATES,
    ActionState,
    HealMode,
    RemediationAction,
    RouterHold,
)
from .heal_preflight import neighbour_token
from .heal_preview import facts_preview
from .heal_store import (
    MAX_ACTIONS,
    MAX_OPEN_PER_ROUTER,
    STORE_MAX_BYTES,
    TERMINAL_RETENTION_S,
)
from .security_views import NO_STORE, RequestError, read_body
from .topology_panel import _PANEL_VIEW_DISABLED_KEY, _panel_open_to_all

_LOGGER = logging.getLogger(__name__)

API_VERSION: Final = 1
BASE_URL: Final = "/api/openwrt_router/enterprise/selfhealing/v1"
VIEW_NAME_PREFIX: Final = "api:openwrt_router:enterprise:selfhealing:v1:"
QUERY_VALUE_MAX: Final = 64
LIMIT_DEFAULT: Final = 50
LIMIT_MAX: Final = 200
OFFSET_MAX: Final = 10_000
PLANS_MAX: Final = 200
_ROUTER_ID: Final = re.compile(r"rtr_[0-9a-f]{32}")
_ACTION_ID: Final = re.compile(r"rem_[0-9a-f]{32}")
_INT: Final = re.compile(r"[0-9]{1,6}")
_STATES: Final = frozenset(s.value for s in ActionState)
_ERROR_TOKEN: Final = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
# A router's display name (C2-G): the device's name or the entry title, at
# most this long, never something that looks like an address (IPv4, IPv6,
# MAC), a dotted host name or the host the entry connects to; such a name
# is left out (the tab then shows its short id).
ROUTER_NAME_MAX: Final = 64
_ADDRESS_LIKE: Final = re.compile(
    r"\d{1,3}(?:\.\d{1,3}){3}"  # IPv4
    r"|(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}"  # MAC
    r"|[0-9a-f]{0,4}:[0-9a-f]{0,4}:[0-9a-f:.]*",  # IPv6
    re.IGNORECASE,
)
_HOST_NAME: Final = re.compile(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", re.IGNORECASE)

ACTIONS_QUERY_KEYS: Final = frozenset({"router_id", "state", "open", "limit", "offset"})
PLANS_QUERY_KEYS: Final = frozenset({"router_id", "action_id"})
# The records ``plans`` answers for: an observe record and the restart that
# waits for its approval (1.59.9: the tab asks the plan of that record and
# offers "Freigeben ..." only with it). A closed list; reading a plan
# creates nothing and approves nothing. A record of another type than the
# observe record is planned only in the states of ``PLANNED_RESTART_STATES``.
PLANNED_ACTION_TYPES: Final = frozenset({OBSERVE_ACTION, SERVICE_RESTART})
PLANNED_RESTART_STATES: Final = frozenset({ActionState.WAITING_APPROVAL})


def _planned(action: RemediationAction) -> bool:
    """Whether ``plans`` answers for the record (closed type list; a
    restart only while it waits for its approval)."""
    if action.action_type not in PLANNED_ACTION_TYPES:
        return False
    return (
        action.action_type == OBSERVE_ACTION or action.state in PLANNED_RESTART_STATES
    )


FACTS_QUERY_KEYS: Final = frozenset({"router_id"})

_MESSAGES: Final[Mapping[str, str]] = {
    "invalid_request": "The request is not valid",
    "body_too_large": "The request body is too large",
    "authorization_denied": "This is available to administrators only",
    "integration_not_loaded": "OpenWrt Router integration not loaded",
    "not_running": "Self-Healing is not running",
    "unknown_action": "Unknown action",
    "unknown_router": "Unknown router",
    "token_type_not_allowed": "This needs a login session, not a long-lived token",
    "write_path_not_released": "Self-Healing actions are not released in this version",
    "rate_limited": "Too many requests, try again shortly",
    "refused": "The request was refused",
    "internal": "The request failed",
}


def _bad(field: str, reason: str = "invalid") -> RequestError:
    return RequestError(400, "invalid_request", field=field, reason=reason)


def error_response(err: RequestError) -> web.Response:
    """The masked error body (``Cache-Control: no-store``)."""
    details: dict[str, str] = {}
    for key, value in (("field", err.field), ("reason", err.reason)):
        if isinstance(value, str) and _ERROR_TOKEN.fullmatch(value):
            details[key] = value
    body = {
        "message": _MESSAGES.get(err.code, _MESSAGES["internal"]),
        "code": err.code if err.code in _MESSAGES else "internal",
        "details": details,
    }
    return HomeAssistantView.json(body, err.status, headers=dict(NO_STORE))


def _where(err: BaseException) -> str:
    """File and line that raised (never the message: it may carry data)."""
    tb = err.__traceback__
    while tb is not None and tb.tb_next is not None:
        tb = tb.tb_next
    if tb is None:
        return "-"
    return f"{tb.tb_frame.f_code.co_filename.rsplit('/', 1)[-1]}:{tb.tb_lineno}"


def _failed(name: str, err: Exception) -> web.Response:
    _LOGGER.warning(
        "Self-Healing route %s failed: %s at %s", name, type(err).__name__, _where(err)
    )
    return error_response(RequestError(500, "internal"))


def _query(request: web.Request, keys: frozenset[str]) -> dict[str, str]:
    """Known keys only, each once, short values."""
    found: dict[str, str] = {}
    for key, value in request.query.items():
        if key not in keys:
            raise _bad("query", "unknown_key")
        if key in found:
            raise _bad(key, "repeated")
        if len(value) > QUERY_VALUE_MAX:
            raise _bad(key, "too_long")
        found[key] = value
    return found


def _int(raw: dict[str, str], key: str, default: int, lo: int, hi: int) -> int:
    value = raw.get(key)
    if value is None:
        return default
    if _INT.fullmatch(value) is None:
        raise _bad(key)
    number = int(value)
    if not lo <= number <= hi:
        raise _bad(key, "out_of_range")
    return number


def _router_id(raw: dict[str, str]) -> str | None:
    value = raw.get("router_id")
    if value is not None and _ROUTER_ID.fullmatch(value) is None:
        raise _bad("router_id")
    return value


def _is_admin(user: Any) -> bool:
    return user is not None and getattr(user, "is_admin", False) is True


def _reader(request: web.Request) -> tuple[HomeAssistant, bool]:
    """Overview rights: 403 for no user or a non-admin while the panel is
    not open to all, then 410 while the panel view is disabled."""
    hass: HomeAssistant = request.app[KEY_HASS]
    user = request.get(KEY_HASS_USER)
    admin = _is_admin(user)
    if user is None or (not admin and not _panel_open_to_all(hass)):
        raise RequestError(403, "authorization_denied")
    if hass.data.get(_PANEL_VIEW_DISABLED_KEY):
        raise RequestError(410, "integration_not_loaded")
    return hass, admin


def _admin(request: web.Request) -> HomeAssistant:
    """Admin-only rights: 403 for every non-admin, then 410."""
    hass: HomeAssistant = request.app[KEY_HASS]
    if not _is_admin(request.get(KEY_HASS_USER)):
        raise RequestError(403, "authorization_denied")
    if hass.data.get(_PANEL_VIEW_DISABLED_KEY):
        raise RequestError(410, "integration_not_loaded")
    return hass


def _engine(hass: HomeAssistant) -> HealEngine:
    engine = async_get_self_healing(hass)
    if engine is None or not engine.loaded:
        raise RequestError(503, "not_running")
    return engine


def write_path_fields(engine: HealEngine | None = None) -> dict[str, Any]:
    """What the reading answers say about the write path (C2-G).

    ``write_path``: a repair can be approved in this build right now (the
    write path is built in, :data:`heal_engine.WRITE_PATH_AVAILABLE`, AND
    the delivery latch is open, :func:`heal_engine.write_path_released`).
    ``write_path_released``: the latch alone. With ``engine`` a router on
    trial counts too; then ``trial`` is true and only the routers with
    ``released`` can be repaired. ``release_mode`` follows
    ``write_path``. Read at call time, so the answer is never more open
    than the writing routes.
    """
    released = (
        heal_engine.write_path_released() if engine is None else engine.any_released()
    )
    usable = released and heal_engine.WRITE_PATH_AVAILABLE is True
    return {
        "release_mode": "approval_only" if usable else "observe_only",
        "write_path": usable,
        "write_path_released": released,
        "trial": engine is not None and engine.on_trial(),
    }


_NAME_TOKEN = re.compile(r"[\s_\-.:/()]+")


def _id_derived(name: str, ids: tuple[str, ...]) -> bool:
    """The name only carries an id (``Router <entry_id>``, ``rtr_…``): no name.

    An id of three or more characters counts anywhere in the name, a
    shorter one as a whole word; a name of six or more characters that is
    a piece of an id (a shortened ``rtr_…``) is an id too.
    """
    folded = name.casefold()
    words = set(_NAME_TOKEN.split(folded))
    for raw in ids:
        ident = raw.strip().casefold() if isinstance(raw, str) else ""
        if not ident:
            continue
        if ident in words or (len(ident) >= 3 and ident in folded):
            return True
        if len(folded) >= 6 and folded in ident:
            return True
    return False


def _plain_name(
    value: Any, host: str | None = None, ids: tuple[str, ...] = ()
) -> str | None:
    """A display name, or None for an empty, too long or address-like one,
    one that is the entry's own host, or one that only carries an id of
    the entry or the router (``Router 01J…``)."""
    if not isinstance(value, str):
        return None
    name = " ".join(value.split())
    if not name or len(name) > ROUTER_NAME_MAX or not name.isprintable():
        return None
    if _ADDRESS_LIKE.search(name) is not None or _HOST_NAME.fullmatch(name):
        return None
    if host is not None and name.casefold() == host.strip().casefold():
        return None
    if _id_derived(name, ids):
        return None
    return name


def router_name(hass: HomeAssistant, engine: HealEngine, router_id: str) -> str | None:
    """The router's name for the tab (memory only, never an address).

    Sources, best first: the name the user gave the device, the device's
    name, the title of the config entry. None when the router has no
    loaded entry, no source has a plain name, or a registry is missing.
    """
    try:
        entry_id = engine.entry_for_router(router_id)
    except Exception:  # noqa: BLE001 - unknown: no name
        return None
    if not entry_id:
        return None
    try:
        entry = hass.config_entries.async_get_entry(entry_id)
    except Exception:  # noqa: BLE001
        entry = None
    return entry_name(hass, entry, entry_id, (entry_id, router_id))


def entry_name(
    hass: HomeAssistant, entry: Any, entry_id: str, ids: tuple[str, ...]
) -> str | None:
    """A router entry's display name (memory only, never an address).

    Sources, best first: the name the user gave the device, the device's
    name, the entry's title, each through :func:`_plain_name` (``ids``: the
    ids a name must not merely carry). None when no source has a plain
    name or the device registry is missing.
    """
    data = getattr(entry, "data", None)
    raw_host = data.get(CONF_HOST) if isinstance(data, Mapping) else None
    host = raw_host if isinstance(raw_host, str) else None
    device: Any = None
    try:
        device = device_for_entry(dr.async_get(hass), entry_id)
    except Exception:  # noqa: BLE001 - no registry (tests, shutdown)
        device = None
    for value in (
        getattr(device, "name_by_user", None),
        getattr(device, "name", None),
        getattr(entry, "title", None),
    ):
        name = _plain_name(value, host, ids)
        if name is not None:
            return name
    return None


def viewer_fields(
    hass: HomeAssistant, request: web.Request, *, admin: bool
) -> dict[str, Any]:
    """Who reads (C2-G): an administrator, and with a login session (the
    only token type the writing routes accept, E5). The tab shows a
    control only when both are true; the routes check again."""
    session = (
        admin
        and _token_type(hass, request, request.get(KEY_HASS_USER)) == TOKEN_TYPE_SESSION
    )
    return {"admin": admin, "session": session}


def _hold(hold: RouterHold | None, safe: float) -> dict[str, Any] | None:
    """A hold without wall times: reason, scope and seconds left (safety
    clock; None: only an administrator ends it)."""
    if hold is None:
        return None
    return {
        "reason": hold.reason.value,
        "fleet": hold.router_id is None,
        "no_end": hold.until is None,
        "remaining_s": None if hold.until is None else max(0, round(hold.until - safe)),
        "action_id": hold.action_id,
    }


def _summary(action: RemediationAction) -> dict[str, Any]:
    """One list row: ids, codes, counts and wall times only."""
    return {
        "action_id": action.action_id,
        "router_id": action.router_id,
        "state": action.state.value,
        "terminal": action.state in TERMINAL_STATES,
        "created_at": action.created_at,
        "updated_at": action.updated_at,
        "action_type": action.action_type,
        "incident_id": action.incident_id,
        "incident_type": action.incident_type,
        "incident_reopen": action.incident_reopen,
        "cause_code": action.cause.code if action.cause is not None else None,
        "cause_level": action.cause.level.value if action.cause is not None else None,
        "decision": action.decision.outcome.value
        if action.decision is not None
        else None,
        "risk_class": int(action.risk.risk_class),
        "flags": action.flags.to_dict(),
    }


def overview_body(
    engine: HealEngine,
    *,
    admin: bool,
    now: float,
    names: Mapping[str, str | None] | None = None,
) -> dict[str, Any]:
    """The overview; for a non-admin only counts (no ids, no hold detail).

    ``names``: router id -> display name (admins only; a router missing
    there has ``name: null``)."""
    store = engine.store
    safe = store.now()
    actions = list(store.actions.values())
    fleet_hold = store.loop.holds.get("")
    fleet_hold = (
        fleet_hold if fleet_hold is not None and fleet_hold.active(safe) else None
    )
    fleet = store.loop.fleet
    paused = fleet.paused(safe)
    routers: list[dict[str, Any]] = []
    held = 0
    for rid in engine.router_ids():
        hold = store.loop.hold_on(rid, safe)
        own = store.loop.holds.get(rid)
        if hold is not None:
            held += 1
        routers.append(
            {
                "router_id": rid,
                "name": None if names is None else names.get(rid),
                "loaded": engine.router_loaded(rid),
                "released": engine.released(rid),
                "configured_mode": store.settings.router(rid).mode.value,
                "effective_mode": engine.effective_mode(rid).value,
                "held": hold is not None,
                "hold": _hold(
                    own if own is not None and own.active(safe) else None, safe
                ),
                "open": open_count(a for a in actions if a.router_id == rid),
            }
        )
    counts = {
        "total": len(actions),
        "open": open_count(actions),
        "by_state": count_by_state(actions),
        "routers": len(routers),
        "routers_held": held,
    }
    body: dict[str, Any] = {
        "v": API_VERSION,
        "status": "on" if engine.module_enabled() else "module_disabled",
        "generated_at": now,
        **write_path_fields(engine),
        "automatic_rollback": "not_available",
        "fleet": {
            "paused": paused,
            "held": fleet_hold is not None,
        },
        "counts": counts,
        "last_activity": engine.last_activity(),
    }
    if not admin:
        # to the minute: no second-exact trail of router events
        last = body["last_activity"]
        if last is not None:
            body["last_activity"] = float(math.floor(last / 60) * 60)
        return body
    body["fleet"].update(
        {
            "pause_reason": fleet.reason if paused else None,
            "pause_remaining_s": max(0, round(fleet.paused_until - safe))
            if paused and fleet.paused_until is not None
            else None,
            "hold": _hold(fleet_hold, safe),
        }
    )
    body["routers"] = routers
    body["pending_incidents"] = engine.pending_count()
    # package I: breakers, cooldowns, fleet pause and what waits for an
    # admin, derived from the records (None: unknown, never "nothing")
    view = engine.escalation()
    body["escalation"] = view.to_dict() if view is not None else None
    return body


# the three choices of docs section 19, in the words of the panel's API
AUTOMATION_CHOICES: Final[Mapping[str, HealMode]] = {
    "watch": HealMode.OBSERVE,
    "ask": HealMode.APPROVAL,
    "auto": HealMode.AUTO_HEAL,
}
REPAIRS_MAX: Final = 10


def automation_body(
    engine: HealEngine,
    *,
    admin: bool,
    now: float,
    names: Mapping[str, str | None] | None = None,
) -> dict[str, Any]:
    """The one choice for the whole home and what came of it (section 19).

    ``choice``: the same for every loaded router, else ``mixed`` (``watch``
    without a router). Non-admins get the choice and counts only."""
    store = engine.store
    by_mode = {mode: name for name, mode in AUTOMATION_CHOICES.items()}
    loaded = [rid for rid in engine.router_ids() if engine.router_loaded(rid)]
    choices = {rid: by_mode[store.settings.router(rid).mode] for rid in loaded}
    # on trial the one choice is the one of the routers on trial
    scope = [rid for rid in loaded if engine.released(rid)] or loaded
    kinds = {choices[rid] for rid in scope}
    repairs = sorted(
        (
            a
            for a in store.actions.values()
            if a.action_type == heal_engine.SERVICE_RESTART
        ),
        key=lambda a: a.updated_at,
        reverse=True,
    )
    # faults a person can have repaired: an open record of the kind the
    # automatic judges, which it left to a person
    log = {row["key"]: row for row in store.auto_log}
    faults = [
        (a, log.get(heal_engine.fault_key(a)))
        for a in store.open_actions()
        if a.action_type == heal_engine.OBSERVE_ACTION
        and a.state is ActionState.PROPOSED
        and a.incident_type == heal_engine.AUTO_INCIDENT
    ]
    waiting = [a for a in repairs if a.state is ActionState.WAITING_APPROVAL]
    body: dict[str, Any] = {
        "v": API_VERSION,
        "status": "on" if engine.module_enabled() else "module_disabled",
        "generated_at": now,
        **write_path_fields(engine),
        "auto_released": heal_engine.auto_heal_released()
        or any(map(engine.auto_released, scope)),
        "choice": (
            "mixed" if len(kinds) > 1 else next(iter(kinds)) if kinds else "watch"
        ),
        "counts": {
            "routers": len(loaded),
            **{
                name: sum(c == name for c in choices.values())
                for name in by_mode.values()
            },
            "faults": len(faults),
            "waiting_approval": len(waiting),
        },
    }
    if not admin:
        return body

    def named(rid: str) -> str | None:
        return None if names is None else names.get(rid)

    body["limits"] = {
        "min_fault_age_s": heal_auto.MIN_FAULT_AGE_S,
        "per_router_24h": heal_auto.MAX_PER_ROUTER_24H,
        "fleet_24h": heal_auto.MAX_FLEET_24H,
    }
    body["routers"] = [
        {
            "router_id": rid,
            "name": named(rid),
            "choice": choices[rid],
            "effective": by_mode[engine.effective_mode(rid)],
            "held": store.router_hold(rid) is not None,
            "released": engine.released(rid),
        }
        for rid in loaded
    ]
    body["faults"] = [
        {
            "action_id": a.action_id,
            "router_id": a.router_id,
            "name": named(a.router_id),
            "since": a.created_at,
            "outcome": None if row is None else row["outcome"],
            "reasons": [] if row is None else row["reasons"],
        }
        for a, row in faults
    ]
    body["repairs"] = [
        {
            "action_id": a.action_id,
            "router_id": a.router_id,
            "name": named(a.router_id),
            "state": a.state.value,
            "automatic": heal_engine.is_automatic(a),
            "updated_at": a.updated_at,
        }
        for a in repairs[:REPAIRS_MAX]
    ]
    body["dry_run"] = [
        {
            "router_id": row["router_id"],
            "name": named(row["router_id"]),
            **{
                k: row[k]
                for k in ("outcome", "reasons", "checks", "first_at", "last_at")
            },
        }
        for row in reversed(store.auto_log)
    ]
    return body


class _View(HomeAssistantView):
    requires_auth = True


class SelfHealingOverviewView(_View):
    """Mode per router, counts, holds, fleet pause, last activity."""

    url = f"{BASE_URL}/overview"
    name = f"{VIEW_NAME_PREFIX}overview"

    async def get(self, request: web.Request) -> web.StreamResponse:
        """Read (no body, no query)."""
        try:
            hass, admin = _reader(request)
            engine = _engine(hass)
            await read_body(request, {})
            _query(request, frozenset())
            names = (
                {rid: router_name(hass, engine, rid) for rid in engine.router_ids()}
                if admin
                else None
            )
            body = overview_body(engine, admin=admin, now=time.time(), names=names)
            body["viewer"] = viewer_fields(hass, request, admin=admin)
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(self.name, err)
        return self.json(body, headers=dict(NO_STORE))


class SelfHealingActionsView(_View):
    """The records, newest first, with filters and paging (admins)."""

    url = f"{BASE_URL}/actions"
    name = f"{VIEW_NAME_PREFIX}actions"

    async def get(self, request: web.Request) -> web.StreamResponse:
        """Read (no body, strict query)."""
        try:
            hass = _admin(request)
            engine = _engine(hass)
            await read_body(request, {})
            raw = _query(request, ACTIONS_QUERY_KEYS)
            router_id = _router_id(raw)
            states: set[str] | None = None
            if "state" in raw:
                states = set(raw["state"].split(","))
                if not states or not states <= _STATES:
                    raise _bad("state", "unknown")
            open_only: bool | None = None
            if "open" in raw:
                if raw["open"] not in ("0", "1"):
                    raise _bad("open")
                open_only = raw["open"] == "1"
            limit = _int(raw, "limit", LIMIT_DEFAULT, 1, LIMIT_MAX)
            offset = _int(raw, "offset", 0, 0, OFFSET_MAX)
            rows = [
                a
                for a in engine.store.actions.values()
                if (router_id is None or a.router_id == router_id)
                and (states is None or a.state.value in states)
                and (open_only is None or (a.state not in TERMINAL_STATES) is open_only)
            ]
            rows.sort(key=lambda a: (-a.created_at, a.action_id))
            body = {
                "v": API_VERSION,
                "generated_at": time.time(),
                "total": len(rows),
                "limit": limit,
                "offset": offset,
                "actions": [_summary(a) for a in rows[offset : offset + limit]],
            }
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(self.name, err)
        return self.json(body, headers=dict(NO_STORE))


class SelfHealingActionView(_View):
    """One record with its whole history (admins)."""

    url = BASE_URL + "/actions/{action_id}"
    name = f"{VIEW_NAME_PREFIX}action"

    async def get(self, request: web.Request, action_id: str) -> web.StreamResponse:
        """Read (no body, no query)."""
        try:
            hass = _admin(request)
            engine = _engine(hass)
            await read_body(request, {})
            _query(request, frozenset())
            if _ACTION_ID.fullmatch(action_id) is None:
                raise _bad("action_id")
            action = engine.store.get(action_id)
            if action is None:
                raise RequestError(404, "unknown_action")
            safe = engine.store.now()
            body = {
                "v": API_VERSION,
                "generated_at": time.time(),
                "action": action.to_dict(),
                "router_hold": _hold(
                    engine.store.loop.hold_on(action.router_id, safe), safe
                ),
                "effective_mode": engine.effective_mode(action.router_id).value,
                # docs 18.10: named in the approval dialog, one confirmation
                # each (None: not readable, an approval is refused)
                "neighbours_to_confirm": neighbours_to_confirm(hass, engine, action),
            }
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(self.name, err)
        return self.json(body, headers=dict(NO_STORE))


class SelfHealingPlansView(_View):
    """What would be proposed and what would block (read only, admins)."""

    url = f"{BASE_URL}/plans"
    name = f"{VIEW_NAME_PREFIX}plans"

    async def get(self, request: web.Request) -> web.StreamResponse:
        """Read (no body, strict query). Creates nothing, changes nothing."""
        try:
            hass = _admin(request)
            engine = _engine(hass)
            await read_body(request, {})
            raw = _query(request, PLANS_QUERY_KEYS)
            router_id = _router_id(raw)
            action_id = raw.get("action_id")
            if action_id is not None and _ACTION_ID.fullmatch(action_id) is None:
                raise _bad("action_id")
            if action_id is not None:
                found = engine.store.get(action_id)
                if found is None:
                    raise RequestError(404, "unknown_action")
                candidates = [found]
            else:
                candidates = engine.store.open_actions(router_id)
            candidates = [
                a
                for a in candidates
                if (router_id is None or a.router_id == router_id) and _planned(a)
            ][:PLANS_MAX]
            body = {
                "v": API_VERSION,
                "generated_at": time.time(),
                **write_path_fields(engine),
                "plans": [engine.plan_for(a).to_dict() for a in candidates],
            }
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(self.name, err)
        return self.json(body, headers=dict(NO_STORE))


def _token_names(hass: HomeAssistant, engine: HealEngine) -> dict[str, str | None]:
    """The display name of each router entry by its neighbour token (docs
    18.12: the routers that make a count of routers behind a lower bound
    are named; never an address). Memory only."""
    out: dict[str, str | None] = {}
    try:
        entries = list(hass.config_entries.async_entries(DOMAIN))
    except Exception:  # noqa: BLE001 - unknown: no names
        return out
    for entry in entries:
        entry_id = getattr(entry, "entry_id", None)
        if not isinstance(entry_id, str):
            continue
        rid = engine.router_id_for_entry(entry_id)
        ids = (entry_id, rid) if isinstance(rid, str) else (entry_id,)
        out[neighbour_token(entry_id)] = entry_name(hass, entry, entry_id, ids)
    return out


class SelfHealingFactsView(_View):
    """Per router its place in Network Intelligence's tree and the facts
    Self-Healing derives for a dnsmasq restart (read only, admins;
    ``heal_preview``). No router call, nothing created or changed."""

    url = f"{BASE_URL}/facts"
    name = f"{VIEW_NAME_PREFIX}facts"

    async def get(self, request: web.Request) -> web.StreamResponse:
        """Read (no body, strict query: ``router_id``)."""
        try:
            hass = _admin(request)
            engine = _engine(hass)
            await read_body(request, {})
            router_id = _router_id(_query(request, FACTS_QUERY_KEYS))
            known = engine.router_ids()
            if router_id is not None and router_id not in known:
                raise RequestError(404, "unknown_router")
            names = {rid: router_name(hass, engine, rid) for rid in known}
            chosen = [rid for rid in known if router_id in (None, rid)]
            body = {
                "v": API_VERSION,
                "generated_at": time.time(),
                **facts_preview(
                    hass, engine, chosen, names, _token_names(hass, engine)
                ),
            }
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(self.name, err)
        return self.json(body, headers=dict(NO_STORE))


# --- the writing routes (C2-E) -----------------------------------------------------------

# The one confirmation an approval needs (E3): the admin checked that the
# saved configuration is the running one ("gespeicherte Konfiguration ist
# die laufende"); without it the engine approves nothing.
ACK_SAVED_CONFIG_IS_RUNNING: Final = "saved_config_is_running"
ACKNOWLEDGEMENTS: Final = frozenset({ACK_SAVED_CONFIG_IS_RUNNING})
# The modes a route may set (E1: Observe stays the default; Auto-Heal is
# refused in C2): a closed list.
SETTABLE_MODES: Final[Mapping[str, HealMode]] = {
    HealMode.OBSERVE.value: HealMode.OBSERVE,
    HealMode.APPROVAL.value: HealMode.APPROVAL,
}
_DENIED: Final = frozenset({"actor_not_admin", "actor_not_verified"})
_NOT_FOUND: Final[Mapping[str, str]] = {
    "unknown_action": "unknown_action",
    "unknown_router": "unknown_router",
}


def _token_type(hass: HomeAssistant, request: web.Request, user: Any) -> str | None:
    """The type of the refresh token the request came with (None: none or
    not the user's). A browser or app login is ``normal``; a long-lived
    access token, the Supervisor and a signed path never decide (E5)."""
    token_id = request.get(KEY_HASS_REFRESH_TOKEN_ID)
    if not isinstance(token_id, str) or not token_id:
        return None
    try:
        token = hass.auth.async_get_refresh_token(token_id)
    except Exception:  # noqa: BLE001 - unknown: refused
        return None
    if token is None or getattr(getattr(token, "user", None), "id", None) != getattr(
        user, "id", object()
    ):
        return None
    token_type = getattr(token, "token_type", None)
    return token_type if isinstance(token_type, str) else None


def _digest(field: str) -> Any:
    def check(value: Any) -> str:
        if not is_sha256(value):
            raise _bad(field)
        return str(value)

    return check


def _acknowledged(value: Any) -> frozenset[str]:
    """A list of known confirmations, each once (a closed list)."""
    if not isinstance(value, list) or len(value) > len(ACKNOWLEDGEMENTS):
        raise _bad("acknowledged")
    if any(not isinstance(v, str) or v not in ACKNOWLEDGEMENTS for v in value):
        raise _bad("acknowledged", "unknown_value")
    if len(set(value)) != len(value):
        raise _bad("acknowledged", "repeated")
    if frozenset(value) != ACKNOWLEDGEMENTS:
        # every confirmation is mandatory (E3): an empty list never passes
        # the route, also not for an approval that is already given
        raise _bad("acknowledged", "missing")
    return frozenset(value)


def _neighbours(value: Any) -> frozenset[str]:
    """The neighbour tokens the admin confirmed (docs 18.10): a list of
    tokens, each once; the engine compares them with the live set."""
    if not isinstance(value, list) or len(value) > NEIGHBOURS_MAX:
        raise _bad("neighbours_confirmed")
    if any(
        not isinstance(v, str) or NEIGHBOUR_TOKEN_RE.fullmatch(v) is None for v in value
    ):
        raise _bad("neighbours_confirmed", "unknown_value")
    if len(set(value)) != len(value):
        raise _bad("neighbours_confirmed", "repeated")
    return frozenset(value)


def neighbours_to_confirm(
    hass: HomeAssistant, engine: HealEngine, action: RemediationAction
) -> list[dict[str, Any]] | None:
    """The router entries the admin must confirm for ``action`` now, as
    ``{"token", "name", "reasons"}`` (a plain display name or None, never
    an address; ``reasons``: ``dns`` - no current data for a DNS restart,
    docs 18.10 - and/or ``placement`` - might hang behind the target, docs
    18.12; sorted by token). One list for both kinds. None: not readable
    (the approval is then refused)."""
    rows_live = engine.routers_to_confirm(action)
    if rows_live is None:
        return None
    rows: list[tuple[str, str | None, tuple[str, ...]]] = []
    for token, entry, reasons in rows_live:
        own_id = str(getattr(entry, "entry_id", ""))
        # review P2-3: the same sources as the router's own name
        rows.append(
            (
                token,
                entry_name(hass, entry, own_id, (own_id, action.router_id)),
                reasons,
            )
        )
    names = _unique_names([(token, name) for token, name, _r in rows])
    return [
        {"token": token, "name": name, "reasons": list(reasons)}
        for (token, _plain, reasons), name in zip(rows, names, strict=True)
    ]


def _unique_names(rows: list[tuple[str, str | None]]) -> list[str | None]:
    """The names of ``(token, name)`` rows, each name that occurs more than
    once (case-insensitive) followed by the start of its token in brackets
    - six characters, more if those are equal too - within
    :data:`ROUTER_NAME_MAX` (review P2-3: the dialog tells two routers of
    the same name apart). None stays None (the tab shows the token)."""
    counts: dict[str, int] = {}
    for _token, name in rows:
        if name is not None:
            counts[name.casefold()] = counts.get(name.casefold(), 0) + 1
    out: list[str | None] = []
    for token, name in rows:
        if name is None or counts[name.casefold()] < 2:
            out.append(name)
            continue
        same = [t for t, n in rows if n is not None and n.casefold() == name.casefold()]
        size = 6
        while size < len(token) and any(
            t != token and t[:size] == token[:size] for t in same
        ):
            size += 1
        suffix = f" ({token[:size]})"
        head = name[: ROUTER_NAME_MAX - len(suffix)].rstrip()
        out.append(f"{head}{suffix}")
    return out


def _router_field(value: Any) -> str:
    if not isinstance(value, str) or _ROUTER_ID.fullmatch(value) is None:
        raise _bad("router_id")
    return value


# the token rule of the model (``heal_model._TOKEN_RE``; review of C2-H,
# P3-4): a component may be any token the loop keys carry
_KEY_PART: Final = _TOKEN_RE


def _key_part(field: str) -> Callable[[Any], str]:
    """One part of a breaker key: a code as ``escalation.keys`` lists it."""

    def check(value: Any) -> str:
        if not isinstance(value, str) or _KEY_PART.fullmatch(value) is None:
            raise _bad(field)
        return value

    return check


def _fleet_field(value: Any) -> bool:
    """``fleet: true`` (the only value; C2-H)."""
    if value is not True:
        raise _bad("fleet")
    return True


def _mode_field(value: Any) -> HealMode:
    if not isinstance(value, str) or value not in SETTABLE_MODES:
        raise _bad("mode", "not_allowed")
    return SETTABLE_MODES[value]


class _WriteView(_View):
    """Rights, body, audit and answer of every writing route.

    Order: 403 ``write_path_not_released`` for everyone while the
    delivery latch (:data:`heal_engine.WRITE_PATH_RELEASED`) is off,
    before anything is read, written or audited; then 403 for every
    non-admin (also while the panel is open to all),
    403 ``token_type_not_allowed`` for anything but a login session (a
    long-lived access token never decides, E5), 410 while the panel view
    is disabled, 503 while no engine runs, then the body (a JSON object of
    at most 4 KiB with known keys only, each checked; 400/413) and the ids
    of the path (exact pattern, then looked up in the store by the engine).
    The engine checks the caller again (admin user, token type, core
    guard). Every call leaves an audit entry: a step that went through is
    audited by the core guard (authorize/consume/approve), a refusal by
    :meth:`HealEngine.audit_refusal` (while no engine runs there is no
    audit to write to: 410/503 are not audited). Home Assistant takes the
    user from the ``Authorization`` bearer header only (no cookie), so a
    cross-site request cannot carry it (no CSRF token needed). Answers
    carry codes and ids only, never an address, a hostname or the input.
    """

    fields: Mapping[str, Any] = {}
    required: tuple[str, ...] = ()
    accepted_status = 200

    async def act(
        self,
        engine: HealEngine,
        actor: Any,
        token_type: str,
        body: dict[str, Any],
        **match: str,
    ) -> FlowResult:
        raise NotImplementedError

    def check_body(self, body: dict[str, Any]) -> None:
        """Checks across the fields of a valid body (400; audited)."""

    def router_of(
        self, engine: HealEngine, body: dict[str, Any], **match: str
    ) -> str | None:
        """The router the call is about (for the audit; None: unknown)."""
        action_id = match.get("action_id")
        if action_id is not None:
            record = engine.store.get(action_id)
            return None if record is None else record.router_id
        rid = body.get("router_id")
        return rid if isinstance(rid, str) else None

    async def _respond(self, request: web.Request, **match: str) -> web.StreamResponse:
        hass: HomeAssistant = request.app[KEY_HASS]
        user = request.get(KEY_HASS_USER)
        engine: HealEngine | None = None
        actor: Any = None
        body: dict[str, Any] = {}
        try:
            # the delivery latch first: read at call time from the module
            # (a router on trial opens it too, the engine then asks per router)
            running = async_get_self_healing(hass)
            if not (
                heal_engine.write_path_released()
                or (running is not None and running.any_released())
            ):
                raise RequestError(403, heal_engine.BLOCK_NOT_RELEASED)
            if running is not None and running.loaded and user is not None:
                user_id = getattr(user, "id", None)
                actor = await async_actor_from_context(
                    hass,
                    Context(user_id=user_id if isinstance(user_id, str) else None),
                )
            if not _is_admin(user):
                self._audit(running, actor, None, "actor_not_admin")
                raise RequestError(403, "authorization_denied")
            token_type = _token_type(hass, request, user)
            if token_type != TOKEN_TYPE_SESSION:
                self._audit(running, actor, None, TOKEN_TYPE_NOT_ALLOWED)
                raise RequestError(403, TOKEN_TYPE_NOT_ALLOWED)
            if hass.data.get(_PANEL_VIEW_DISABLED_KEY):
                raise RequestError(410, "integration_not_loaded")
            engine = _engine(hass)
            if actor is None:
                raise RequestError(503, "not_running")
            try:
                _query(request, frozenset())
                body = await read_body(request, self.fields, required=self.required)
                self.check_body(body)
                action_id = match.get("action_id")
                if action_id is not None and _ACTION_ID.fullmatch(action_id) is None:
                    raise _bad("action_id")
            except RequestError as err:
                self._audit(engine, actor, None, err.code)
                raise
            result = await self.act(engine, actor, token_type, body, **match)
            if not result.ok:
                self._audit(
                    engine, actor, self.router_of(engine, body, **match), result.code
                )
                raise _refusal(result.code)
            answer = {
                "v": API_VERSION,
                "ok": True,
                "code": result.code,
                "action": None if result.action is None else _summary(result.action),
            }
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            self._audit(engine, actor, None, "internal")
            return _failed(self.name, err)
        return self.json(answer, self.accepted_status, headers=dict(NO_STORE))

    @staticmethod
    def _audit(engine: Any, actor: Any, router_id: str | None, code: str) -> None:
        if engine is None or actor is None:
            return
        try:
            engine.audit_refusal(router_id, actor, code)
        except Exception as err:  # noqa: BLE001 - never the answer's problem
            _LOGGER.debug("Self-Healing: route audit failed (%s)", type(err).__name__)


def _refusal(code: str) -> RequestError:
    """The answer to an engine refusal: 403, 404, 429 or 409 with the code."""
    if code == heal_engine.BLOCK_PREFLIGHT_RATE_LIMITED:
        # C2-H: one preflight per router and 30 s (the guard's rate limit)
        return RequestError(429, "rate_limited", reason=code)
    if code in _DENIED:
        return RequestError(403, "authorization_denied")
    if code == TOKEN_TYPE_NOT_ALLOWED:
        return RequestError(403, TOKEN_TYPE_NOT_ALLOWED)
    if code == heal_engine.BLOCK_NOT_RELEASED:  # only other routers are on trial
        return RequestError(403, code)
    if code in _NOT_FOUND:
        return RequestError(404, _NOT_FOUND[code])
    return RequestError(409, "refused", reason=code)


class SelfHealingSettingsView(_WriteView):
    """GET: the settings as stored, the module switch and the fixed limits.
    POST (C2-E): set one router's mode, ``observe`` or ``approval``."""

    url = f"{BASE_URL}/settings"
    name = f"{VIEW_NAME_PREFIX}settings"
    fields: Mapping[str, Any] = {"router_id": _router_field, "mode": _mode_field}
    required = ("router_id", "mode")

    async def get(self, request: web.Request) -> web.StreamResponse:
        """Read (no body, no query)."""
        try:
            hass = _admin(request)
            engine = _engine(hass)
            await read_body(request, {})
            _query(request, frozenset())
            body = {
                "v": API_VERSION,
                "generated_at": time.time(),
                "module_switch": self_healing_enabled(hass),
                **write_path_fields(engine),
                "settings": engine.store.settings.to_dict(),
                "limits": {
                    "max_actions": MAX_ACTIONS,
                    "max_open_per_router": MAX_OPEN_PER_ROUTER,
                    "store_max_bytes": STORE_MAX_BYTES,
                    "terminal_retention_s": TERMINAL_RETENTION_S,
                },
            }
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(self.name, err)
        return self.json(body, headers=dict(NO_STORE))

    async def post(self, request: web.Request) -> web.StreamResponse:
        """Change the mode (body ``{"router_id", "mode"}``)."""
        return await self._respond(request)

    async def act(
        self,
        engine: HealEngine,
        actor: Any,
        token_type: str,
        body: dict[str, Any],
        **match: str,
    ) -> FlowResult:
        return await engine.async_set_mode(
            body["router_id"], body["mode"], actor, token_type=token_type
        )


class SelfHealingPreflightView(_WriteView):
    """Ask for the preflight of a proposed record (admins; 202)."""

    url = f"{BASE_URL}/actions/{{action_id}}/preflight"
    name = f"{VIEW_NAME_PREFIX}action:preflight"
    accepted_status = 202

    async def post(self, request: web.Request, action_id: str) -> web.StreamResponse:
        """Start it (empty body)."""
        return await self._respond(request, action_id=action_id)

    async def act(
        self,
        engine: HealEngine,
        actor: Any,
        token_type: str,
        body: dict[str, Any],
        **match: str,
    ) -> FlowResult:
        return await engine.async_request_preflight(
            match["action_id"], actor, token_type=token_type
        )


class SelfHealingApproveView(_WriteView):
    """Approve one execution of a waiting record (admins, E4).

    Body ``{"binding_hash", "preflight_fingerprint", "acknowledged"}``:
    the binding and fingerprint the admin saw, and the confirmation
    ``saved_config_is_running`` (E3). Optional ``neighbours_confirmed``:
    the neighbour tokens the admin confirmed by name (docs 18.10; the
    action view lists them as ``neighbours_to_confirm``). A repeated approval with the same
    binding answers the same and never calls the router a second time.
    """

    url = f"{BASE_URL}/actions/{{action_id}}/approve"
    name = f"{VIEW_NAME_PREFIX}action:approve"
    fields: Mapping[str, Any] = {
        "binding_hash": _digest("binding_hash"),
        "preflight_fingerprint": _digest("preflight_fingerprint"),
        "acknowledged": _acknowledged,
        "neighbours_confirmed": _neighbours,
    }
    required = ("binding_hash", "preflight_fingerprint", "acknowledged")

    async def post(self, request: web.Request, action_id: str) -> web.StreamResponse:
        """Approve."""
        return await self._respond(request, action_id=action_id)

    async def act(
        self,
        engine: HealEngine,
        actor: Any,
        token_type: str,
        body: dict[str, Any],
        **match: str,
    ) -> FlowResult:
        return await engine.async_approve(
            match["action_id"],
            actor,
            binding_hash=body["binding_hash"],
            fingerprint=body["preflight_fingerprint"],
            token_type=token_type,
            config_acknowledged=ACK_SAVED_CONFIG_IS_RUNNING in body["acknowledged"],
            neighbours_confirmed=body.get("neighbours_confirmed", frozenset()),
        )


class _EndView(_WriteView):
    """Reject, cancel or escalate a record (admins, empty body)."""

    method_name = ""

    async def post(self, request: web.Request, action_id: str) -> web.StreamResponse:
        """End it."""
        return await self._respond(request, action_id=action_id)

    async def act(
        self,
        engine: HealEngine,
        actor: Any,
        token_type: str,
        body: dict[str, Any],
        **match: str,
    ) -> FlowResult:
        call = getattr(engine, self.method_name)
        return await call(match["action_id"], actor, token_type=token_type)


class SelfHealingRejectView(_EndView):
    """Reject a waiting record."""

    url = f"{BASE_URL}/actions/{{action_id}}/reject"
    name = f"{VIEW_NAME_PREFIX}action:reject"
    method_name = "async_reject"


class SelfHealingCancelView(_EndView):
    """Cancel a record before its call."""

    url = f"{BASE_URL}/actions/{{action_id}}/cancel"
    name = f"{VIEW_NAME_PREFIX}action:cancel"
    method_name = "async_cancel"


class SelfHealingEscalateView(_EndView):
    """Hand a record to manual handling."""

    url = f"{BASE_URL}/actions/{{action_id}}/escalate"
    name = f"{VIEW_NAME_PREFIX}action:escalate"
    method_name = "async_escalate"


class SelfHealingReleaseHoldView(_WriteView):
    """Release one router's hold, body ``{"router_id"}``, or the fleet's
    hold, body ``{"fleet": true}`` (C2-H); exactly one of the two."""

    url = f"{BASE_URL}/holds/release"
    name = f"{VIEW_NAME_PREFIX}holds:release"
    fields: Mapping[str, Any] = {"router_id": _router_field, "fleet": _fleet_field}

    async def post(self, request: web.Request) -> web.StreamResponse:
        """Release."""
        return await self._respond(request)

    def check_body(self, body: dict[str, Any]) -> None:
        """Exactly one target; the engine never guesses."""
        if ("router_id" in body) == ("fleet" in body):
            raise _bad("body", "router_id_or_fleet")

    async def act(
        self,
        engine: HealEngine,
        actor: Any,
        token_type: str,
        body: dict[str, Any],
        **match: str,
    ) -> FlowResult:
        if "fleet" in body:
            return await engine.async_release_fleet_hold(actor, token_type=token_type)
        return await engine.async_release_hold(
            body["router_id"], actor, token_type=token_type
        )


class SelfHealingAcknowledgeBreakerView(_WriteView):
    """Acknowledge an open breaker (admins; C2-H). Body ``{"router_id",
    "action_type", "component"}``: the key as ``escalation.keys`` lists it."""

    url = f"{BASE_URL}/breakers/acknowledge"
    name = f"{VIEW_NAME_PREFIX}breakers:acknowledge"
    fields: Mapping[str, Any] = {
        "router_id": _router_field,
        "action_type": _key_part("action_type"),
        "component": _key_part("component"),
    }
    required = ("router_id", "action_type", "component")

    async def post(self, request: web.Request) -> web.StreamResponse:
        """Acknowledge."""
        return await self._respond(request)

    async def act(
        self,
        engine: HealEngine,
        actor: Any,
        token_type: str,
        body: dict[str, Any],
        **match: str,
    ) -> FlowResult:
        return await engine.async_acknowledge_breaker(
            body["router_id"],
            body["action_type"],
            body["component"],
            actor,
            token_type=token_type,
        )


def _choice_field(value: Any) -> HealMode:
    if not isinstance(value, str) or value not in AUTOMATION_CHOICES:
        raise _bad("choice", "not_allowed")
    return AUTOMATION_CHOICES[value]


def _consent_field(value: Any) -> bool:
    if value is not True:
        raise _bad("standing_consent")
    return True


class SelfHealingAutomationView(_WriteView):
    """GET: the choice for the whole home and the dry run (section 19).
    POST: set the choice for every loaded router, or for ``router_id``;
    ``auto`` needs ``standing_consent: true`` and the second latch."""

    url = f"{BASE_URL}/automation"
    name = f"{VIEW_NAME_PREFIX}automation"
    fields: Mapping[str, Any] = {
        "choice": _choice_field,
        "router_id": _router_field,
        "standing_consent": _consent_field,
    }
    required = ("choice",)

    async def get(self, request: web.Request) -> web.StreamResponse:
        """Read (no body, no query)."""
        try:
            hass, admin = _reader(request)
            engine = _engine(hass)
            await read_body(request, {})
            _query(request, frozenset())
            names = (
                {rid: router_name(hass, engine, rid) for rid in engine.router_ids()}
                if admin
                else None
            )
            body = automation_body(engine, admin=admin, now=time.time(), names=names)
            body["viewer"] = viewer_fields(hass, request, admin=admin)
        except RequestError as err:
            return error_response(err)
        except Exception as err:  # noqa: BLE001 - logged by type, a 500
            return _failed(self.name, err)
        return self.json(body, headers=dict(NO_STORE))

    async def post(self, request: web.Request) -> web.StreamResponse:
        """Change the choice."""
        return await self._respond(request)

    async def act(
        self,
        engine: HealEngine,
        actor: Any,
        token_type: str,
        body: dict[str, Any],
        **match: str,
    ) -> FlowResult:
        return await engine.async_set_automation(
            body["choice"],
            actor,
            token_type=token_type,
            router_id=body.get("router_id"),
            standing_consent=body.get("standing_consent") is True,
        )


class SelfHealingReleaseStuckView(_EndView):
    """End a record that hangs in a running state (admins; C2-H): it becomes
    "manual recovery required" and its router stays held."""

    url = f"{BASE_URL}/actions/{{action_id}}/release-stuck"
    name = f"{VIEW_NAME_PREFIX}action:release_stuck"
    method_name = "async_release_stuck"


SELF_HEALING_VIEWS: Final[tuple[type[HomeAssistantView], ...]] = (
    SelfHealingOverviewView,
    SelfHealingActionsView,
    SelfHealingActionView,
    SelfHealingSettingsView,
    SelfHealingPlansView,
    SelfHealingFactsView,
    SelfHealingPreflightView,
    SelfHealingApproveView,
    SelfHealingRejectView,
    SelfHealingCancelView,
    SelfHealingEscalateView,
    SelfHealingReleaseHoldView,
    SelfHealingAcknowledgeBreakerView,
    SelfHealingReleaseStuckView,
    SelfHealingAutomationView,
)
# The route table with the right each route needs ("reader": admins, and
# other users while the panel is open to all; "admin": admins only).
ROUTE_ACCESS: Final[Mapping[str, str]] = {
    SelfHealingOverviewView.url: "reader",
    SelfHealingActionsView.url: "admin",
    SelfHealingActionView.url: "admin",
    SelfHealingSettingsView.url: "admin",
    SelfHealingPlansView.url: "admin",
    SelfHealingFactsView.url: "admin",
    SelfHealingAutomationView.url: "reader",
}
# The writing routes (C2-E): admins with a login session only (never a
# long-lived access token), whatever the panel's setting.
WRITE_ROUTES: Final[frozenset[str]] = frozenset(
    {
        SelfHealingSettingsView.url,
        SelfHealingPreflightView.url,
        SelfHealingApproveView.url,
        SelfHealingRejectView.url,
        SelfHealingCancelView.url,
        SelfHealingEscalateView.url,
        SelfHealingReleaseHoldView.url,
        SelfHealingAcknowledgeBreakerView.url,
        SelfHealingReleaseStuckView.url,
        SelfHealingAutomationView.url,
    }
)


@callback
def async_register_self_healing_views(hass: HomeAssistant) -> None:
    """Register the routes once per HA instance (only once the engine ran)."""
    if getattr(hass, "http", None) is None:
        return
    bound: set[str] = hass.data.setdefault(DATA_SELF_HEALING_VIEWS_BOUND, set())
    for view_class in SELF_HEALING_VIEWS:
        if view_class.name not in bound:
            hass.http.register_view(view_class())
            bound.add(view_class.name)


__all__ = [
    "API_VERSION",
    "BASE_URL",
    "ROUTE_ACCESS",
    "SELF_HEALING_VIEWS",
    "WRITE_ROUTES",
    "async_register_self_healing_views",
    "overview_body",
    "router_name",
    "viewer_fields",
    "write_path_fields",
]
