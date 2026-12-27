"""Syslog receiver start race at HA startup (release 1.57.2).

All router entries share one Security Center and each calls ``async_activate``
while the first receiver is still binding. Old code saw a "not listening"
receiver, closed it and rebound onto its own port (``port_in_use``).

The bind uses a FIXED loopback port here: a factory on port 0 can never
collide, which is why the race went unseen.
"""

from __future__ import annotations

import asyncio
import logging
import socket
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from core_test_provider import (
    short_tmp_path,  # noqa: F401 - short tmp_path (Windows path limit)
)
from test_net_engine import make_hass
from test_security_center import (
    coordinator,
    disks,  # noqa: F401 - fixture
    sec_disk,
)

from custom_components.openwrt_router import security_center
from custom_components.openwrt_router.security_center import (
    async_release_security_center,
    async_setup_security_center,
    default_settings,
)
from custom_components.openwrt_router.security_syslog import (
    REASON_PORT_IN_USE,
    SyslogReceiver,
)

LOOP = "127.0.0.1"
ENTRIES = 6


def free_port() -> int:
    """A UDP port that is free now (bind port 0, read it, close)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((LOOP, 0))
        return int(sock.getsockname()[1])


def fixed_port_factory(made: list[SyslogReceiver]) -> Any:
    """Receivers that really bind the configured port on loopback."""

    def make(*, port: int, on_backlog: Any = None, **_kw: Any) -> SyslogReceiver:
        rx = SyslogReceiver(port=port, host=LOOP, on_backlog=on_backlog)
        made.append(rx)
        return rx

    return make


def syslog_warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.levelno >= logging.WARNING and "syslog receiver" in r.getMessage()
    ]


async def setup_all(hass: Any) -> Any:
    centers = await asyncio.gather(
        *(
            async_setup_security_center(
                hass, SimpleNamespace(entry_id=f"r{i}"), coordinator()
            )
            for i in range(ENTRIES)
        )
    )
    assert len({id(c) for c in centers}) == 1
    return centers[0]


def enable_syslog(disks: Any, port: int) -> None:  # noqa: F811
    sec_disk(disks).data = {
        "settings": {
            **default_settings(),
            "enabled": True,
            "log_path": "syslog",
            "syslog_port": port,
        }
    }


async def test_six_entries_start_one_receiver_without_warning(
    disks,  # noqa: F811
    caplog: pytest.LogCaptureFixture,
) -> None:
    port = free_port()
    enable_syslog(disks, port)
    made: list[SyslogReceiver] = []
    hass = make_hass()
    with (
        patch.object(security_center, "SyslogReceiver", fixed_port_factory(made)),
        caplog.at_level(logging.DEBUG),
    ):
        center = await setup_all(hass)
    try:
        listening = [rx for rx in made if rx.listening]
        assert len(listening) == 1 and center.syslog is listening[0]
        assert listening[0].bound_port == port
        assert center.counters["syslog_starts"] == 1 and len(made) == 1
        assert syslog_warnings(caplog) == []
    finally:
        for i in range(ENTRIES):
            await async_release_security_center(hass, f"r{i}")
    assert [rx.listening for rx in made] == [False]


async def test_foreign_port_holder_gives_one_warning_not_six(
    disks,  # noqa: F811
    caplog: pytest.LogCaptureFixture,
) -> None:
    blocker = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    blocker.bind((LOOP, 0))
    port = blocker.getsockname()[1]
    enable_syslog(disks, port)
    made: list[SyslogReceiver] = []
    hass = make_hass()
    try:
        with (
            patch.object(security_center, "SyslogReceiver", fixed_port_factory(made)),
            caplog.at_level(logging.DEBUG),
        ):
            center = await setup_all(hass)
        rx = center.syslog
        assert rx is not None and not rx.listening
        assert rx.reason == REASON_PORT_IN_USE
        assert len(syslog_warnings(caplog)) == 1
        assert center.counters["syslog_starts"] == 1 and len(made) == 1
        for i in range(ENTRIES):
            await async_release_security_center(hass, f"r{i}")
    finally:
        blocker.close()


async def test_failed_bind_waits_for_the_retry_then_binds(
    disks,  # noqa: F811
) -> None:
    blocker = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    blocker.bind((LOOP, 0))
    port = blocker.getsockname()[1]
    enable_syslog(disks, port)
    made: list[SyslogReceiver] = []
    hass = make_hass()
    with patch.object(security_center, "SyslogReceiver", fixed_port_factory(made)):
        center = await async_setup_security_center(
            hass, SimpleNamespace(entry_id="r0"), coordinator()
        )
        failed = center.syslog
        assert failed is not None and failed.bind_failed
        blocker.close()
        await center.async_sync_log_source()  # settings change: no rebind
        assert center.syslog is failed and len(made) == 1
        await center.async_sync_log_source(retry=True)  # the timed retry
        assert center.syslog is not failed and center.syslog.listening
        assert not failed.listening and center.counters["syslog_starts"] == 2
        await async_release_security_center(hass, "r0")
