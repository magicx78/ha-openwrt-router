"""New devices: one watcher per Home Assistant (docs/new-devices.md).

Off until an administrator switches it on. Then it looks once a minute at
what the last polls already brought (no router call), keeps the list of new
devices and sends one message per device to the chosen phones.

What a decision does:

* **allow** - the device belongs here. Its name goes into the device records,
  the Security Center (when it runs) counts it as known.
* **guest** - nothing on a router: no router can move a device to another
  Wi-Fi. The panel shows the QR code of the guest network.
* **block** - the internet pause (``pause_engine``) when it is set up. Without
  it the device is only noted as refused and told again when it comes back.

Never blocked: Home Assistant, routers, switches, the device that asks, and
any device that is not on the list of new ones. Every decision can be taken
back (``async_reopen``).

From the phone only "allow" works without the panel; it needs the phone of an
administrator. "Block" always opens the panel, which asks first.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Mapping
from dataclasses import replace
from datetime import timedelta
from typing import Any, Final

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import slugify

from .const import DATA_NEWCOMERS, DOMAIN, NEWCOMERS_STORE_KEY, is_switch_entry
from .core_models import async_actor_from_context
from .device_records import RecordError, async_get_device_records, mac_key
from .device_views import collect_devices
from .guest_wifi import looks_like_guest, network_list
from .mac_utils import is_locally_administered
from .newcomer_model import ALLOWED, BLOCKED, GUEST, OPEN, Book, Item, Sighting
from .newcomer_text import allowed_message, device_message, many_message, test_message
from .night_views import _known_macs
from .pause_engine import local_macs, pause_enabled, protected_macs
from .pause_views import async_add_and_pause, async_resume_and_remove
from .security_center import SecurityCenterError, async_get_security_center
from .security_trust import TrustState

_LOGGER = logging.getLogger(__name__)

TICK: Final = timedelta(seconds=60)
SAVE_DELAY_S: Final = 600.0
MOBILE_APP: Final = "mobile_app"
EVENT_PHONE_ACTION: Final = "mobile_app_notification_action"
ACTION_ALLOW: Final = "OPENWRT_NEW_ALLOW_"
TAG: Final = "openwrt_new_"
# More than this at once is one message ("4 neue Geräte").
MANY: Final = 3


class NewcomerError(Exception):
    """A refused decision; ``code`` is what the panel translates."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class Newcomers:
    """The running watcher; see the module docstring."""

    def __init__(self, hass: HomeAssistant, *, store: Any = None, now: Any = time.time):
        self.hass = hass
        self._store = store or Store(hass, 1, NEWCOMERS_STORE_KEY)
        self._now = now
        self.loaded = False
        self.enabled = False
        self.strict = False
        self.phones: list[str] = []  # entry ids of the companion app
        self.book = Book()
        self.here: dict[str, Sighting] = {}  # the last look, any network
        self._own: frozenset[str] = frozenset()
        self._dirty = False
        self._busy: set[str] = set()

    # --- life cycle ---------------------------------------------------------

    async def async_start(self) -> None:
        """Read the store, then watch. An unreadable store stays untouched."""
        raw = await self._store.async_load()
        if isinstance(raw, Mapping):
            self.enabled = raw.get("enabled") is True
            self.strict = raw.get("strict") is True
            phones = raw.get("phones")
            self.phones = [
                p
                for p in (phones if isinstance(phones, list) else [])
                if isinstance(p, str)
            ]
            self.book = Book.from_dict(raw.get("book"))
        self._own = await self.hass.async_add_executor_job(local_macs)
        self.loaded = True
        self.hass.bus.async_listen(EVENT_PHONE_ACTION, self._on_phone)
        async_track_time_interval(
            self.hass, self._async_tick, TICK, cancel_on_shutdown=True
        )

    def _data(self) -> dict[str, Any]:
        self._dirty = False
        return {
            "enabled": self.enabled,
            "strict": self.strict,
            "phones": list(self.phones),
            "book": self.book.to_dict(),
        }

    def save(self, delay: float = 1.0) -> None:
        """Write soon; a delay already running is not started anew."""
        if delay < SAVE_DELAY_S or not self._dirty:
            self._dirty = True
            self._store.async_delay_save(self._data, delay)

    @callback
    def forget_router(self, entry_id: str) -> None:
        """A removed router learns anew when it is added again."""
        if self.book.routers.pop(entry_id, None) is not None:
            self.save()

    # --- looking ----------------------------------------------------------------

    def _entries(self) -> list[Any]:
        entries = self.hass.config_entries.async_entries(DOMAIN)
        return [
            e
            for e in entries
            if not is_switch_entry(e)
            and getattr(e, "disabled_by", None) is None
            and getattr(e, "source", None) != "ignore"
        ]

    @staticmethod
    def _answers(entry: Any) -> bool:
        """The router answered its last poll."""
        coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
        return (
            getattr(entry, "state", None) is ConfigEntryState.LOADED
            and getattr(coordinator, "last_update_success", False) is True
            and getattr(coordinator, "data", None) is not None
        )

    def protected(self) -> frozenset[str]:
        """Home Assistant, routers and switches (as the device lists spell a MAC)."""
        found = protected_macs(self.hass, self._own)
        return frozenset(k for m in found if (k := mac_key(m)) is not None)

    def look(self) -> tuple[dict[str, Sighting], dict[str, Any]]:
        """(devices seen right now, everything the routers know)."""
        entries = self._entries()
        found = collect_devices(entries)
        own = self.protected()
        guests = {n["ssid"] for n in network_list(self.hass, False)["networks"]}
        # The Wi-Fi devices of a router that does not answer look like cable
        # devices at the next one: then a cable proves nothing.
        cable = all(self._answers(e) for e in entries)
        seen: dict[str, Sighting] = {}
        self.here = {}
        for mac, facts in found.items():
            link = facts.get("link")
            if mac in own or link is None or (link == "cable" and not cable):
                continue
            private = facts.get("random_mac")
            sighting = Sighting(
                mac=mac,
                hostname=facts.get("hostname"),
                ip=facts.get("ip"),
                link=link,
                router=facts.get("router"),
                router_id=facts.get("router_id"),
                ssid=facts.get("ssid"),
                private=private
                if isinstance(private, bool)
                else is_locally_administered(mac),
            )
            self.here[mac] = sighting
            ssid = sighting.ssid or ""
            # Guests belong into the guest network: nobody is told about them.
            if ssid not in guests and not looks_like_guest(ssid):
                seen[mac] = sighting
        return seen, found

    def _recognised(self) -> Any:
        records = async_get_device_records(self.hass)
        center = async_get_security_center(self.hass)
        trust = None if center is None or not center.enabled else center.trust
        known = {k for m in _known_macs(self.hass) if (k := mac_key(m)) is not None}
        now = self._now()

        def check(mac: str) -> bool:
            if records is not None and records.name_of(mac):
                return True
            if trust is not None and trust.state(mac, now) is TrustState.KNOWN:
                return True
            return mac in known

        return check

    async def _async_tick(self, _now: Any = None) -> None:
        if not self.enabled:
            return
        try:
            await self.async_tick()
        except Exception as err:  # noqa: BLE001 - the routers work without it
            _LOGGER.warning("New devices not checked (%s)", type(err).__name__)

    async def async_tick(self) -> None:
        """One look, then the messages that are due."""
        seen, _found = self.look()
        now = self._now()
        routers = [e.entry_id for e in self._entries() if self._answers(e)]
        if self.book.observe(seen, now, self._recognised(), routers):
            self.save(SAVE_DELAY_S)
        due = self.book.due(now, strict=self.strict)
        if not due:
            return
        self.save()
        if len(due) > MANY:
            await self._async_send(many_message(self.german, len(due)))
            return
        for item in due:
            await self._async_send(self._message(item))

    # --- settings -----------------------------------------------------------------

    @callback
    def async_configure(
        self, *, enabled: bool, strict: bool, phones: list[str]
    ) -> None:
        """Save the settings; switching on takes over every device there is."""
        if enabled and not self.enabled:
            open_items = {k: i for k, i in self.book.items.items() if i.state != OPEN}
            self.book = Book(items=open_items)
            _seen, found = self.look()
            learned: dict[str, str | None] = {}
            for mac, facts in found.items():
                name = facts.get("hostname") if is_locally_administered(mac) else None
                learned[mac] = name
            records = async_get_device_records(self.hass)
            for mac in records.macs() if records is not None else ():
                learned.setdefault(mac, None)
            for mac in self._tracked():
                learned.setdefault(mac, None)
            refused = {i.mac for i in self.book.items.values() if i.state != ALLOWED}
            for mac in refused:
                learned.pop(mac, None)
            self.book.learn(learned, self._now())
        self.enabled, self.strict = enabled, strict
        offered = {p["id"] for p in self.phones_offered()}
        self.phones = [p for p in dict.fromkeys(phones) if p in offered]
        self.save()

    def _tracked(self) -> set[str]:
        """Devices that have a tracker, also those that are away."""
        found = set()
        for entity in list(er.async_get(self.hass).entities.values()):
            if entity.platform == DOMAIN and entity.domain == "device_tracker":
                tail = str(entity.unique_id).rsplit("_tracker_", 1)[-1]
                if (mac := mac_key(tail.removeprefix("wired_"))) is not None:
                    found.add(mac)
        return found

    # --- phones -------------------------------------------------------------------

    @property
    def german(self) -> bool:
        """The language of the messages."""
        return str(getattr(self.hass.config, "language", "en")).startswith("de")

    def _service(self, entry: Any) -> str | None:
        name = entry.data.get("device_name")
        service = slugify(f"{MOBILE_APP}_{name}") if isinstance(name, str) else ""
        return service if self.hass.services.has_service("notify", service) else None

    def phones_offered(self) -> list[dict[str, str]]:
        """Phones with the companion app that can get a message."""
        return [
            {
                "id": entry.entry_id,
                "name": str(entry.data.get("device_name") or entry.title),
                "user": str(entry.data.get("user_id") or ""),
            }
            for entry in self.hass.config_entries.async_entries(MOBILE_APP)
            if self._service(entry) is not None
        ]

    async def _async_send(self, message: Mapping[str, Any]) -> int:
        """To every chosen phone, else into Home Assistant; number of phones."""
        sent = 0
        for entry in self.hass.config_entries.async_entries(MOBILE_APP):
            if entry.entry_id not in self.phones:
                continue
            if (service := self._service(entry)) is None:
                continue
            try:
                await self.hass.services.async_call(
                    "notify", service, dict(message["phone"]), blocking=True
                )
                sent += 1
            except Exception as err:  # noqa: BLE001 - one phone must not stop the rest
                _LOGGER.warning(
                    "Message about a new device not sent (%s)", type(err).__name__
                )
        if not sent and (note := message.get("note")):
            from homeassistant.components.persistent_notification import async_create

            async_create(self.hass, note, message["phone"]["title"], message["tag"])
        return sent

    def _message(self, item: Item) -> dict[str, Any]:
        guest = any(
            n["active"] is not False for n in network_list(self.hass, True)["networks"]
        )
        return device_message(
            self.german,
            item,
            name=self.name_of(item),
            can_block=self.can_block(),
            has_guest=guest,
            allow_action=f"{ACTION_ALLOW}{item.id}",
            tag=f"{TAG}{item.id}",
        )

    async def async_test(self) -> int:
        """A message to try the phones; the number that took it."""
        return await self._async_send(test_message(self.german))

    @callback
    def _on_phone(self, event: Event) -> None:
        action = event.data.get("action")
        if self.enabled and isinstance(action, str) and action.startswith(ACTION_ALLOW):
            self.hass.async_create_task(
                self._async_phone_allow(action.removeprefix(ACTION_ALLOW), event)
            )

    async def _async_phone_allow(self, item_id: str, event: Event) -> None:
        user_id = event.context.user_id
        user = await self.hass.auth.async_get_user(user_id) if user_id else None
        if user is None or not user.is_active or not user.is_admin:
            _LOGGER.warning("A new device was not allowed: no administrator")
            return
        item = self.book.items.get(item_id)
        if item is None or item.state != OPEN:
            await self.async_clear_message(item_id)
            return
        try:
            await self.async_allow(item_id, event.context)
        except NewcomerError as err:
            _LOGGER.warning("A new device was not allowed (%s)", err.code)
            return
        await self._async_send(
            allowed_message(self.german, self.name_of(item), item_id, f"{TAG}{item_id}")
        )

    async def async_clear_message(self, item_id: str) -> None:
        """Take the message off the phones and out of Home Assistant."""
        from homeassistant.components.persistent_notification import async_dismiss

        tag = f"{TAG}{item_id}"
        async_dismiss(self.hass, tag)
        await self._async_send(
            {"phone": {"message": "clear_notification", "data": {"tag": tag}}}
        )

    # --- decisions ------------------------------------------------------------------

    def name_of(self, item: Item) -> str | None:
        """The name a person knows, else what the device calls itself."""
        records = async_get_device_records(self.hass)
        return (records.name_of(item.mac) if records else None) or item.hostname

    def can_block(self) -> bool:
        """The internet pause is released and set up on a gateway."""
        return any(
            pause_enabled(e) and getattr(e, "state", None) is ConfigEntryState.LOADED
            for e in self._entries()
        )

    def _get(self, item_id: str) -> Item:
        if (item := self.book.items.get(item_id)) is None:
            raise NewcomerError("not_found")
        if item_id in self._busy:
            raise NewcomerError("busy")
        return item

    async def async_allow(
        self,
        item_id: str,
        context: Context,
        *,
        name: str | None = None,
        same: bool = False,
    ) -> None:
        """The device belongs here. ``same``: it is the guessed device and
        takes over that one's record."""
        item = await self._async_lift(self._get(item_id), context)
        records = async_get_device_records(self.hass)
        changes: dict[str, Any] = {}
        old = records.get(item.guess) if same and records and item.guess else None
        if old is not None:
            changes = {
                "name": old.name,
                "kind": old.kind,
                "owner": old.owner,
                "note": old.note,
            }
        if name and name.strip():
            changes["name"] = name
        if changes and records is not None:
            try:
                await records.async_update(item.mac, changes)
            except RecordError as err:
                raise NewcomerError("invalid_name") from err
        item = replace(
            item,
            state=ALLOWED,
            decided=self._now(),
            told=True,
            trusted=item.trusted or await self._async_trust(item.mac, True, context),
        )
        self.book.put(item)
        self.book.learn(
            {item.mac: item.hostname if item.private else None}, self._now()
        )
        self.save()

    async def async_guest(self, item_id: str, context: Context) -> None:
        """The device should use the guest network; a person moves it."""
        item = await self._async_lift(self._get(item_id), context)
        await self._async_untrust(item, context)
        self._decide(item, GUEST)

    async def async_block(self, item_id: str, context: Context) -> None:
        """Refuse the device; with the internet pause also hold it off."""
        item = self._get(item_id)
        if item.mac in self.protected():
            raise NewcomerError("protected")
        await self._async_untrust(item, context)
        if self.can_block() and not item.paused:
            self._busy.add(item_id)
            try:
                await async_add_and_pause(
                    self.hass, item.mac, self.name_of(item) or item.mac, context
                )
            except HomeAssistantError as err:
                raise NewcomerError("repair_running") from err
            except Exception as err:
                code = getattr(err, "code", None) or getattr(err, "reason", None)
                raise NewcomerError(str(code or "not_confirmed")) from err
            finally:
                self._busy.discard(item_id)
            item = replace(item, paused=True)
        self._decide(item, BLOCKED)

    async def async_reopen(self, item_id: str, context: Context) -> None:
        """Take a decision back; the device is undecided again."""
        item = await self._async_lift(self._get(item_id), context)
        await self._async_untrust(item, context)
        self._decide(item, OPEN)

    def _decide(self, item: Item, state: str) -> None:
        self.book.known.pop(item.mac, None)
        self.book.put(
            replace(
                item,
                state=state,
                decided=self._now(),
                told=True,
                told_again=None,
                trusted=False,
            )
        )
        self.save()

    async def _async_lift(self, item: Item, context: Context) -> Item:
        """Give the internet back; the entry stays as it is when that fails."""
        if not item.paused:
            return item
        self._busy.add(item.id)
        try:
            await async_resume_and_remove(self.hass, item.mac, context)
        except Exception as err:
            code = getattr(err, "code", None) or getattr(err, "reason", None)
            raise NewcomerError(str(code or "not_confirmed")) from err
        finally:
            self._busy.discard(item.id)
        item = replace(item, paused=False)
        self.book.put(item)
        return item

    async def _async_untrust(self, item: Item, context: Context) -> None:
        if item.trusted:
            await self._async_trust(item.mac, False, context)

    async def _async_trust(self, mac: str, known: bool, context: Context) -> bool:
        """Tell the Security Center; True when the state changed there."""
        center = async_get_security_center(self.hass)
        if center is None or not center.enabled:
            return False
        if known and center.trust.state(mac, self._now()) is TrustState.KNOWN:
            return False
        actor = await async_actor_from_context(self.hass, context)
        try:
            if known:
                await center.async_confirm_device(mac, actor=actor)
            else:
                await center.async_unconfirm_device(mac, actor=actor)
        except SecurityCenterError as err:
            _LOGGER.debug("Security Center did not take it (%s)", err)
            return False
        return True


@callback
def async_get_newcomers(hass: HomeAssistant) -> Newcomers | None:
    """The watcher once its store is read, else None."""
    engine = hass.data.get(DATA_NEWCOMERS)
    return engine if isinstance(engine, Newcomers) and engine.loaded else None


async def async_setup_newcomers(hass: HomeAssistant) -> None:
    """Create the watcher and its routes once per Home Assistant instance."""
    if DATA_NEWCOMERS in hass.data:
        return
    engine = hass.data[DATA_NEWCOMERS] = Newcomers(hass)
    from .newcomer_views import async_register_newcomer_views

    async_register_newcomer_views(hass)
    await engine.async_start()
