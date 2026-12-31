"""New devices: the messages, German or English (docs/new-devices.md).

They leave the house through the push service of the companion app, so they
carry the name and the router, never a MAC, an IP address or a Wi-Fi name.
"""

from __future__ import annotations

from typing import Any, Final

from .newcomer_model import BLOCKED, Item
from .oui import lookup_vendor

PANEL: Final = "/openwrt-topology"


def panel_path(item_id: str | None = None, what: str | None = None) -> str:
    """The panel, with a device to show and what was tapped."""
    if item_id is None:
        return f"{PANEL}?new=list"
    return f"{PANEL}?new={item_id}" + (f"&do={what}" if what else "")


def _name(german: bool, item: Item, name: str | None) -> str:
    if name:
        return f"„{name}“" if german else f'"{name}"'
    if item.private:
        # Phones, tablets and laptops hide their maker this way.
        return (
            "Ein Gerät ohne Namen, vermutlich ein Handy"
            if german
            else "A device without a name, probably a phone"
        )
    if vendor := lookup_vendor(item.mac):
        return f"Ein Gerät von {vendor}" if german else f"A device made by {vendor}"
    return "Ein Gerät ohne Namen" if german else "A device without a name"


def _message(title: str, text: str, path: str, tag: str, **data: Any) -> dict[str, Any]:
    return {
        "tag": tag,
        "note": f"{text}\n\n[{title}]({path})",
        "phone": {
            "title": title,
            "message": text,
            "data": {
                "tag": tag,
                "group": "openwrt_new",
                "url": path,  # iOS
                "clickAction": path,  # Android
                **data,
            },
        },
    }


def device_message(
    german: bool,
    item: Item,
    *,
    name: str | None,
    can_block: bool,
    has_guest: bool,
    allow_action: str,
    tag: str,
) -> dict[str, Any]:
    """One new device, or a refused one that is back."""
    who = _name(german, item, name)
    cable = item.link == "cable"
    if german:
        place = "am Kabel" if cable else "im WLAN"
        at = f" ({item.router})" if item.router else ""
        if item.state == BLOCKED:
            title = "Nicht erlaubtes Gerät ist wieder da"
            text = f"{who} ist wieder {place}{at}."
        else:
            title = "Neues Gerät in deinem Netz"
            text = f"{who} ist neu {place}{at}. Kennst du es?"
            if item.like_blocked:
                text += " Es heißt wie ein Gerät, das du nicht erlaubt hast."
    else:
        place = "on a cable" if cable else "on your Wi-Fi"
        at = f" ({item.router})" if item.router else ""
        if item.state == BLOCKED:
            title = "A refused device is back"
            text = f"{who} is {place} again{at}."
        else:
            title = "New device in your network"
            text = f"{who} is new {place}{at}. Do you know it?"
            if item.like_blocked:
                text += " It has the same name as a device you refused."
    actions: list[dict[str, Any]] = []
    if item.state != BLOCKED:
        actions.append(
            {
                "action": allow_action,
                "title": "Erlauben" if german else "Allow",
                "authenticationRequired": True,
            }
        )
        if has_guest and not cable:
            actions.append(
                {
                    "action": "URI",
                    "title": "Gäste-WLAN" if german else "Guest Wi-Fi",
                    "uri": panel_path(item.id, "guest"),
                }
            )
        if can_block:
            block = "Sperren" if german else "Block"
        else:
            # without the internet pause nothing is blocked: say so on the button
            block = "Nur vermerken" if german else "Note only"
        actions.append(
            {
                "action": "URI",
                "title": block,
                "uri": panel_path(item.id, "block"),
                "destructive": True,
            }
        )
    return _message(title, text, panel_path(item.id), tag, actions=actions)


def many_message(german: bool, count: int) -> dict[str, Any]:
    """Several at once: one message, the list is in the panel."""
    title = "Neue Geräte in deinem Netz" if german else "New devices in your network"
    text = (
        f"{count} Geräte sind neu. Sieh dir die Liste an."
        if german
        else f"{count} devices are new. Have a look at the list."
    )
    return _message(title, text, panel_path(), "openwrt_new_list")


def allowed_message(
    german: bool, name: str | None, item_id: str, tag: str
) -> dict[str, Any]:
    """Takes the place of the question once it was answered on a phone."""
    if german:
        title, text = "Gerät erlaubt", f"{name or 'Das Gerät'} gehört jetzt dazu."
        text += " Antippen, um ihm einen Namen zu geben oder es zurückzunehmen."
    else:
        title, text = "Device allowed", f"{name or 'The device'} belongs here now."
        text += " Tap to give it a name or to take this back."
    return _message(title, text, panel_path(item_id), tag)


def test_message(german: bool) -> dict[str, Any]:
    """Shows that a phone gets messages."""
    title = "Test von deinem Netzwerk" if german else "Test from your network"
    text = (
        "So meldet sich ein neues Gerät auf diesem Handy."
        if german
        else "This is how a new device is told on this phone."
    )
    message = _message(title, text, panel_path(), "openwrt_new_test")
    message.pop("note")  # only phones are tested
    return message
