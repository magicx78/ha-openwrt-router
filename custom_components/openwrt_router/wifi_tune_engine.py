"""Fleet Wi-Fi tuning: the automatic channel choice on real routers.

Developer document: ``docs/wifi-tuning.md``, section "Automatische Kanalwahl".
One :class:`AutoChannel` per Home Assistant instance.

What it does: once a night (:data:`NIGHT_HOUR`) and when an administrator
asks, it takes the steps of class ``auto`` from :mod:`wifi_tune` and hands
them to :func:`wifi_tune_run.async_run`, which applies at most ONE, reads
back and puts the old channel back when the radio is not on the new one.

Three things must be true before a router is called:

* the delivery latch :data:`WIFI_AUTO_RELEASED` (a code constant) is open;
* an administrator switched the automatic channel choice on (off on
  delivery, stored per Home Assistant instance);
* it is not paused: a run that had to put a channel back, or could not,
  pauses the automatic until an administrator switches it on again.

And for every run: every router of the installation answered its last poll
(a missing router would make its channels look free), and no other run is
going. :class:`RouterWriter` is the only caller of
``api.async_set_radio_channel``; it writes under the repair lock of
:mod:`heal_guard`, so never while Self-Healing works on the router, and each
write is in the audit log. It only ever sets a channel of
``api.TUNE_CHANNELS`` on a radio whose config section it found without doubt.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Final

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store

from .change_log import (
    ORIGIN_TUNING,
    Change,
    ChangeError,
    ChangeUnknownError,
    Item,
    async_register_undo,
)
from .const import DOMAIN
from .wifi_tune import CLASS_AUTO, NARROW_FROM, NARROW_TO
from .wifi_tune_run import (
    DEFAULT_SETTLE_S,
    RESULT_LOCKED,
    RESULT_NOTHING,
    RESULT_ROLLBACK_FAILED,
    RESULT_ROLLED_BACK,
    RESULT_WRITE_REFUSED,
    async_run,
)

_LOGGER = logging.getLogger(__name__)

# The delivery latch: a code constant, no option or user can flip it. Open
# since 1.68.0 with the owner's approval; what really switches the automatic
# on is the administrator's switch (off on delivery).
WIFI_AUTO_RELEASED: Final = True

DATA_KEY: Final = f"{DOMAIN}_wifi_auto_channel"
STORE_KEY: Final = f"{DOMAIN}.wifi_auto_channel"
STORE_VERSION: Final = 1
NOTIFICATION_ID: Final = f"{DOMAIN}_wifi_auto_channel"

# Local time of the nightly run: few people use the Wi-Fi then.
NIGHT_HOUR: Final = 3
NIGHT_MINUTE: Final = 30
KEEP_RUNS: Final = 20

STATE_LOCKED: Final = "locked"
STATE_OFF: Final = "off"
STATE_ON: Final = "on"
STATE_PAUSED: Final = "paused"
STATE_RUNNING: Final = "running"

TRIGGER_NIGHT: Final = "night"
TRIGGER_ADMIN: Final = "admin"

RESULT_OFF: Final = "switched_off"
RESULT_PAUSED: Final = "paused"
RESULT_BUSY: Final = "already_running"
RESULT_INCOMPLETE: Final = "fleet_incomplete"
RESULT_NIGHT_REST: Final = "night_rest"
RESULT_VACATION: Final = "vacation"

# A run with one of these results pauses the automatic: a person looks first.
_PAUSING: Final = frozenset(
    {RESULT_ROLLED_BACK, RESULT_ROLLBACK_FAILED, RESULT_WRITE_REFUSED}
)


def wifi_auto_released() -> bool:
    """The delivery latch, read at call time."""
    return WIFI_AUTO_RELEASED is True


class RouterWriter:
    """The channels of real routers (:class:`wifi_tune_run.RadioWriter`).

    Reads are a fresh poll of the router (what the radio really sends on).
    A write finds the radio's config section by band and configured channel;
    more or less than one match means no write, and so does a radio that
    carries a client, mesh or WDS interface (checked again here, from the
    router's own config, whatever the plan said). The section is remembered,
    so putting the old channel back reaches the same radio.
    """

    def __init__(self, hass: HomeAssistant, context: Context | None = None) -> None:
        self.hass = hass
        self._context = context
        self._sections: dict[tuple[str, str], str] = {}
        self._seen: dict[tuple[str, str], int] = {}
        self._width: dict[tuple[str, str], int] = {}
        self._standard: dict[tuple[str, str], str] = {}

    def _entry(self, entry_id: str) -> Any:
        entry = self.hass.config_entries.async_get_entry(entry_id)
        return entry if entry is not None and entry.domain == DOMAIN else None

    async def read_channel(self, entry_id: str, phy: str) -> int | None:
        """Poll the router and return the radio's channel; None: no answer."""
        from .fleet import radios_of

        entry = self._entry(entry_id)
        runtime = getattr(entry, "runtime_data", None)
        coordinator = getattr(runtime, "coordinator", None)
        self._width.pop((entry_id, phy), None)
        if coordinator is None:
            return None
        await coordinator.async_refresh()
        found = [
            r for r in radios_of(entry_id, entry.title, coordinator) if r.phy == phy
        ]
        if len(found) != 1 or found[0].backhaul:
            # unknown, not unique, or the radio is a link to another router
            return None
        self._seen[(entry_id, phy)] = found[0].channel
        self._width[(entry_id, phy)] = found[0].width
        return found[0].channel

    async def read_width(self, entry_id: str, phy: str) -> int | None:
        """The radio's width at the poll :meth:`read_channel` just made."""
        return self._width.get((entry_id, phy))

    async def _section(
        self, api: Any, key: tuple[str, str], channel: int, width: int | None = None
    ) -> str:
        """The radio's ``wifi-device`` section, "" when it is not certain.

        ``width``: the width the radio has today, for a width step; the
        section's configured width must be exactly that.
        """
        from .api import async_read_radio_sections

        if key in self._sections and (width is None or key in self._standard):
            return self._sections[key]
        current = self._seen.get(key)
        sections = await async_read_radio_sections(api)
        if current is None or sections is None:
            return ""
        band = "2g" if channel <= 14 else "5g"
        if (current <= 14) != (channel <= 14):
            return ""
        matches = [
            s
            for s in sections
            if s["band"] == band
            and s["disabled"] == "0"
            and s["channel"] == str(current)
            and (width is None or _htmode(s.get("htmode"))[1] == width)
        ]
        if len(matches) == 1 and matches[0]["link"] != "0":
            # second check, from the router's own config: this radio carries
            # a client, mesh or WDS interface and is never changed
            _LOGGER.warning(
                "Automatic channel choice: the radio carries a link between "
                "routers, nothing written"
            )
            return ""
        if len(matches) != 1:
            _LOGGER.warning(
                "Automatic channel choice: %d config sections fit the radio, "
                "nothing written",
                len(matches),
            )
            return ""
        self._sections[key] = matches[0]["section"]
        self._standard[key] = _htmode(matches[0].get("htmode"))[0]
        return matches[0]["section"]

    async def set_width(self, entry_id: str, phy: str, width: int) -> bool:
        """Write the channel width under the repair lock; False: not certain.

        Only from 160 to 80 MHz and back as the way back, on the channel the radio has, and the
        standard (HE, VHT, EHT) stays what the router's config says.
        """
        from .api import TUNE_HTMODES, async_set_radio_htmode
        from .heal_guard import TARGET_WIFI, ManualAction, async_manual_action

        entry = self._entry(entry_id)
        api = getattr(getattr(entry, "runtime_data", None), "api", None)
        key = (entry_id, phy)
        channel, today = self._seen.get(key), self._width.get(key)
        # the first write only ever goes from 160 to 80 MHz; 160 MHz is
        # written only as the way back, to the section narrowed before
        # (also when the radio does not answer or never changed)
        known = key in self._standard
        if (
            api is None
            or channel is None
            or width not in (NARROW_FROM, NARROW_TO)
            or (not known and (today, width) != (NARROW_FROM, NARROW_TO))
        ):
            return False
        try:
            async with async_manual_action(
                self.hass,
                entry_id,
                ManualAction.WIFI_WIDTH,
                TARGET_WIFI,
                self._context,
            ) as outcome:
                outcome.note(self._change(KIND_WIDTH, key, today, width))
                section = await self._section(
                    api, key, channel, None if known else today
                )
                htmode = f"{self._standard.get(key, '')}{width}"
                done = (
                    bool(section)
                    and htmode in TUNE_HTMODES
                    and await async_set_radio_htmode(api, section, htmode)
                )
                outcome.report(done)
        except HomeAssistantError:
            return False
        return done

    async def set_channel(self, entry_id: str, phy: str, channel: int) -> bool:
        """Write the channel under the repair lock; False: nothing certain."""
        from .api import async_set_radio_channel
        from .heal_guard import TARGET_WIFI, ManualAction, async_manual_action

        entry = self._entry(entry_id)
        api = getattr(getattr(entry, "runtime_data", None), "api", None)
        if api is None:
            return False
        try:
            async with async_manual_action(
                self.hass,
                entry_id,
                ManualAction.WIFI_CHANNEL,
                TARGET_WIFI,
                self._context,
            ) as outcome:
                key = (entry_id, phy)
                outcome.note(
                    self._change(KIND_CHANNEL, key, self._seen.get(key), channel)
                )
                section = await self._section(api, key, channel)
                done = bool(section) and await async_set_radio_channel(
                    api, section, channel
                )
                outcome.report(done)
        except HomeAssistantError:
            # Self-Healing works on this router right now
            return False
        return done

    def _change(
        self, kind: str, key: tuple[str, str], before: int | None, after: int
    ) -> Change:
        """For the list of changes; without a known old value no way back."""
        channel = self._seen.get(key) or 0
        return Change(
            kind=kind,
            ref=key[1],
            before=before,
            after=after,
            detail={"band": "2.4g" if channel <= 14 else "5g"},
            origin=ORIGIN_TUNING if self._context is None else None,
            final=before is None,
        )

    async def async_put_back(self, item: Item) -> None:
        """Take one channel or width of the list of changes back."""
        phy, value = item.ref, item.before
        channel = await self.read_channel(item.entry_id, phy)
        if channel is None:
            raise ChangeError("no_answer")
        if item.kind == KIND_CHANNEL:
            if channel != item.after:
                raise ChangeError("is_changed")
            done = await self.set_channel(item.entry_id, phy, value)
        else:
            key = (item.entry_id, phy)
            today = self._width.get(key)
            if today != item.after:
                raise ChangeError("is_changed")
            entry = self._entry(item.entry_id)
            # finds the radio's section and standard: widening is only
            # allowed on a radio that is known for certain
            await self._section(entry.runtime_data.api, key, channel, today)
            done = await self.set_width(item.entry_id, phy, value)
        if not done:
            raise ChangeError("action_failed")


KIND_CHANNEL: Final = "wifi.channel"
KIND_WIDTH: Final = "wifi.width"


async def _radio_state(hass: HomeAssistant, item: Item) -> int:
    """Channel or width of the last poll."""
    from .fleet import radios_of

    entry = hass.config_entries.async_get_entry(item.entry_id)
    coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
    found = [r for r in radios_of(item.entry_id, "", coordinator) if r.phy == item.ref]
    if len(found) != 1:
        raise ChangeUnknownError
    return int(found[0].channel if item.kind == KIND_CHANNEL else found[0].width)


async def _radio_back(hass: HomeAssistant, item: Item, context: Context) -> None:
    from .wifi_pass_engine import wifi_password_running

    tuning = async_get_auto_channel(hass)
    if wifi_password_running(hass) or (tuning is not None and tuning.running):
        raise ChangeError("busy")
    await RouterWriter(hass, context).async_put_back(item)


@callback
def async_register_radio_undo(hass: HomeAssistant) -> None:
    """Channel and width can be taken back from the list of changes."""
    for kind in (KIND_CHANNEL, KIND_WIDTH):
        async_register_undo(
            hass, kind, state=_radio_state, undo=_radio_back, asks_router=False
        )


def _htmode(value: Any) -> tuple[str, int]:
    """("HE", 160) from "HE160"; ("", 0) for anything else."""
    text = str(value or "").upper()
    for standard in ("EHT", "VHT", "HE"):
        rest = text[len(standard) :]
        if text.startswith(standard) and rest.isdigit():
            return standard, int(rest)
    return "", 0


class AutoChannel:
    """Switch, nightly run, history and pause of the automatic channel choice."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        store: Any = None,
        writer: Callable[[Context | None], Any] | None = None,
        released: Callable[[], bool] = wifi_auto_released,
        settle_s: float = DEFAULT_SETTLE_S,
        sleep: Callable[[float], Awaitable[Any]] | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.hass = hass
        self._store = store or Store(hass, STORE_VERSION, STORE_KEY)
        self._writer = writer or (lambda context: RouterWriter(hass, context))
        self._released = released
        self._settle_s = settle_s
        self._sleep = sleep
        self._clock = clock
        self.enabled = False
        self.narrow = True
        self.paused: str | None = None
        self.runs: list[dict[str, Any]] = []
        self.running = False
        self.loaded = False

    async def async_start(self) -> None:
        """Read the store and wait for the night."""
        raw = await self._store.async_load()
        if isinstance(raw, Mapping):
            self.enabled = raw.get("enabled") is True
            self.narrow = raw.get("narrow") is not False
            paused = raw.get("paused")
            self.paused = paused if isinstance(paused, str) and paused else None
            runs = raw.get("runs")
            self.runs = [r for r in (runs if isinstance(runs, list) else []) if _ok(r)][
                :KEEP_RUNS
            ]
        self.loaded = True
        async_track_time_change(
            self.hass,
            self._on_night,
            hour=NIGHT_HOUR,
            minute=NIGHT_MINUTE,
            second=0,
        )

    async def _on_night(self, _now: Any = None) -> None:
        if self.enabled and self.paused is None and self._released():
            await self.async_run(TRIGGER_NIGHT)

    def _save(self) -> None:
        self._store.async_delay_save(
            lambda: {
                "enabled": self.enabled,
                "narrow": self.narrow,
                "paused": self.paused,
                "runs": list(self.runs),
            },
            1.0,
        )

    @callback
    def status(self) -> dict[str, Any]:
        """The state for the panel: codes, times and router titles only."""
        released = self._released()
        if not released:
            state = STATE_LOCKED
        elif self.running:
            state = STATE_RUNNING
        elif not self.enabled:
            state = STATE_OFF
        elif self.paused:
            state = STATE_PAUSED
        else:
            state = STATE_ON
        return {
            "released": released,
            "writer": True,
            "state": state,
            "enabled": self.enabled,
            "narrow": self.narrow,
            "paused": self.paused,
            "night": f"{NIGHT_HOUR:02d}:{NIGHT_MINUTE:02d}",
            "runs": list(self.runs),
        }

    @callback
    def set_enabled(self, on: bool) -> dict[str, Any]:
        """The administrator's switch; switching on also ends a pause."""
        self.enabled = on is True
        if self.enabled:
            self.paused = None
        self._save()
        _LOGGER.info("Automatic channel choice switched %s", "on" if on else "off")
        return self.status()

    @callback
    def set_narrow(self, on: bool) -> dict[str, Any]:
        """May a run make a 160 MHz channel 80 MHz wide? Writes nothing."""
        self.narrow = on is True
        self._save()
        _LOGGER.info("Automatic channel width switched %s", "on" if on else "off")
        return self.status()

    async def async_run(
        self, trigger: str, context: Context | None = None
    ) -> dict[str, Any]:
        """One run under all rules of the module; returns its record."""
        from .fleet import fleet_complete, fleet_loaded, wifi_tuning_steps
        from .night_engine import night_rest_dark
        from .replace_engine import replace_running
        from .vacation_engine import vacation_active
        from .wifi_pass_engine import wifi_password_running

        if not self._released():
            return self._record(trigger, RESULT_LOCKED, keep=False)
        if not self.enabled:
            return self._record(trigger, RESULT_OFF, keep=False)
        if self.paused:
            return self._record(trigger, RESULT_PAUSED, keep=False)
        if trigger == TRIGGER_NIGHT and vacation_active(self.hass):
            # nobody is at home to help when a change goes wrong
            return self._record(trigger, RESULT_VACATION, keep=False)
        if (
            self.running
            or wifi_password_running(self.hass)
            or replace_running(self.hass)
        ):
            return self._record(trigger, RESULT_BUSY, keep=False)
        self.running = True
        try:
            if not fleet_complete(self.hass):
                # no router loaded at all: nothing to tell, night after night
                return self._record(
                    trigger, RESULT_INCOMPLETE, keep=fleet_loaded(self.hass)
                )
            if night_rest_dark(self.hass):
                # a silent radio is missing in the plan: its channel looks free
                return self._record(trigger, RESULT_NIGHT_REST)
            steps = [s for s in wifi_tuning_steps(self.hass) if s.cls == CLASS_AUTO]
            kwargs: dict[str, Any] = {}
            if self._sleep is not None:
                kwargs["sleep"] = self._sleep
            outcome = await async_run(
                steps,
                self._writer(context),
                released=self._released,
                settle_s=self._settle_s,
                **kwargs,
            )
        finally:
            self.running = False
        if outcome.result in _PAUSING:
            self.paused = outcome.result
        record = self._record(
            trigger, outcome.result, outcome.applied, list(outcome.journal)
        )
        if outcome.journal:
            self._notify(record)
        return record

    def _record(
        self,
        trigger: str,
        result: str,
        applied: int = 0,
        journal: list[dict[str, Any]] | None = None,
        *,
        keep: bool = True,
    ) -> dict[str, Any]:
        record = {
            "at": int(self._clock()),
            "trigger": trigger,
            "result": result,
            "applied": applied,
            "journal": journal or [],
        }
        # a night with nothing to do is the normal case: keep only the last
        if keep:
            if (
                result == RESULT_NOTHING
                and self.runs
                and self.runs[0]["result"] == RESULT_NOTHING
            ):
                self.runs[0] = record
            else:
                self.runs.insert(0, record)
            del self.runs[KEEP_RUNS:]
            self._save()
        return record

    def _notify(self, record: Mapping[str, Any]) -> None:
        """Tell the people in Home Assistant about a change or a failed one."""
        try:
            from homeassistant.components.persistent_notification import async_create

            title, text = notification_text(record, self.hass.config.language)
            async_create(self.hass, text, title, NOTIFICATION_ID)
        except Exception as err:  # noqa: BLE001 - a notice never breaks a run
            _LOGGER.debug("No notification for the channel change: %s", err)


def _ok(record: Any) -> bool:
    return (
        isinstance(record, dict)
        and isinstance(record.get("at"), int)
        and isinstance(record.get("result"), str)
        and isinstance(record.get("journal"), list)
    )


_TEXT: Final = {
    "de": {
        "title": "WLAN-Abstimmung",
        "applied": "{router}: Kanal {old} auf Kanal {new} umgestellt ({radio}).",
        "rolled_back": (
            "{router}: Der Wechsel auf Kanal {new} hat nicht geklappt. "
            "Der alte Kanal {old} ist wieder eingestellt."
        ),
        "rollback_failed": (
            "{router}: Der Wechsel auf Kanal {new} hat nicht geklappt, und der "
            "alte Kanal {old} ließ sich nicht wieder einstellen. Bitte nachsehen."
        ),
        "write_refused": "{router}: Der Router hat den Kanalwechsel abgelehnt.",
        "state_changed": (
            "{router}: Der Kanal wurde inzwischen von anderer Stelle geändert. "
            "Nichts umgestellt."
        ),
        "paused": "Die automatische Kanalwahl pausiert, bis ein Administrator "
        "sie wieder einschaltet.",
        "width_applied": (
            "{router}: Kanalbreite von {old} auf {new} MHz verkleinert "
            "(Kanal {channel}, {radio})."
        ),
        "width_rolled_back": (
            "{router}: Die Kanalbreite {new} MHz hat nicht geklappt. "
            "Die alte Breite {old} MHz ist wieder eingestellt."
        ),
        "width_rollback_failed": (
            "{router}: Die Kanalbreite {new} MHz hat nicht geklappt, und die "
            "alte Breite {old} MHz ließ sich nicht wieder einstellen. "
            "Bitte nachsehen."
        ),
        "width_write_refused": (
            "{router}: Der Router hat die neue Kanalbreite abgelehnt."
        ),
        "width_state_changed": (
            "{router}: Kanal oder Kanalbreite wurden inzwischen von anderer "
            "Stelle geändert. Nichts umgestellt."
        ),
    },
    "en": {
        "title": "Wi-Fi tuning",
        "applied": "{router}: channel {old} changed to channel {new} ({radio}).",
        "rolled_back": (
            "{router}: the change to channel {new} did not work. "
            "The old channel {old} is set again."
        ),
        "rollback_failed": (
            "{router}: the change to channel {new} did not work, and the old "
            "channel {old} could not be set again. Please have a look."
        ),
        "write_refused": "{router}: the router refused the channel change.",
        "state_changed": (
            "{router}: the channel was changed from elsewhere meanwhile. "
            "Nothing changed."
        ),
        "paused": "The automatic channel choice is paused until an "
        "administrator switches it on again.",
        "width_applied": (
            "{router}: channel width narrowed from {old} to {new} MHz "
            "(channel {channel}, {radio})."
        ),
        "width_rolled_back": (
            "{router}: the channel width {new} MHz did not work. "
            "The old width {old} MHz is set again."
        ),
        "width_rollback_failed": (
            "{router}: the channel width {new} MHz did not work, and the old "
            "width {old} MHz could not be set again. Please have a look."
        ),
        "width_write_refused": "{router}: the router refused the new channel width.",
        "width_state_changed": (
            "{router}: channel or channel width were changed from elsewhere "
            "meanwhile. Nothing changed."
        ),
    },
}


def notification_text(record: Mapping[str, Any], language: str) -> tuple[str, str]:
    """Title and text of the notification for one run."""
    text = _TEXT["de" if str(language).lower().startswith("de") else "en"]
    lines = []
    for e in record.get("journal", []):
        if not isinstance(e, Mapping):
            continue
        code = str(e.get("outcome"))
        if e.get("kind") == "width":
            code = f"width_{code}"
        if code in text and code != "paused":
            lines.append(
                text[code].format(
                    router=e.get("router"),
                    radio=e.get("radio"),
                    old=e.get("from"),
                    new=e.get("to"),
                    channel=e.get("channel"),
                )
            )
    if record.get("result") in _PAUSING:
        lines.append(text["paused"])
    return text["title"], "\n\n".join(lines)


@callback
def async_get_auto_channel(hass: HomeAssistant) -> AutoChannel | None:
    """The controller once its store is read, else None."""
    engine = hass.data.get(DATA_KEY)
    return engine if isinstance(engine, AutoChannel) and engine.loaded else None


@callback
def narrow_allowed(hass: HomeAssistant) -> bool:
    """False when the administrator keeps channels at 160 MHz."""
    engine = async_get_auto_channel(hass)
    return engine is None or engine.narrow


@callback
def automation_status(hass: HomeAssistant) -> dict[str, Any]:
    """The ``automation`` part of the tuning answer."""
    engine = async_get_auto_channel(hass)
    if engine is not None:
        return engine.status()
    return {
        "released": wifi_auto_released(),
        "writer": True,
        "state": STATE_LOCKED if not wifi_auto_released() else STATE_OFF,
        "enabled": False,
        "narrow": True,
        "paused": None,
        "night": f"{NIGHT_HOUR:02d}:{NIGHT_MINUTE:02d}",
        "runs": [],
    }


async def async_setup_auto_channel(hass: HomeAssistant) -> None:
    """Create the controller once per Home Assistant instance."""
    if DATA_KEY in hass.data:
        return
    engine = hass.data[DATA_KEY] = AutoChannel(hass)
    await engine.async_start()


__all__ = [
    "WIFI_AUTO_RELEASED",
    "AutoChannel",
    "RouterWriter",
    "async_get_auto_channel",
    "async_setup_auto_channel",
    "automation_status",
    "narrow_allowed",
    "notification_text",
    "wifi_auto_released",
]
