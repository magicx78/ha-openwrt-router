"""The only module that talks to openwrt.org (read-only, two public files).

* ``/.versions.json``: which releases are current (about 1 KB)
* ``/releases/<version>/.overview.json``: every device with an image of that
  release (about 400 KB). The complete list is loaded and searched locally,
  so the request does not tell which device is looked up.

Nothing about the user, the network or the routers is sent: fixed URLs, no
query, no cookies, and a neutral user agent instead of Home Assistant's own,
which names its version.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Final

import aiohttp

from .release_check import parse_version

_LOGGER = logging.getLogger(__name__)

BASE_URL: Final = "https://downloads.openwrt.org"
USER_AGENT: Final = "openwrt-release-check"
_TIMEOUT: Final = aiohttp.ClientTimeout(total=60)
_MAX_BYTES: Final = 4 * 1024 * 1024


class ReleaseSourceError(Exception):
    """openwrt.org gave no usable answer."""


@dataclass(frozen=True, slots=True)
class Fetched:
    """One answer; ``payload`` is None if nothing changed since ``etag``."""

    payload: Any | None
    etag: str | None


async def async_fetch_index(
    session: aiohttp.ClientSession, etag: str | None = None
) -> Fetched:
    """Load the list of releases."""
    return await _async_fetch(session, f"{BASE_URL}/.versions.json", etag)


async def async_fetch_devices(
    session: aiohttp.ClientSession, release: str, etag: str | None = None
) -> Fetched:
    """Load the device list of one release."""
    if parse_version(release) is None:
        raise ReleaseSourceError("not a release number")
    url = f"{BASE_URL}/releases/{release}/.overview.json"
    return await _async_fetch(session, url, etag)


async def _async_fetch(
    session: aiohttp.ClientSession, url: str, etag: str | None
) -> Fetched:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if etag:
        headers["If-None-Match"] = etag
    try:
        async with session.get(
            url, headers=headers, timeout=_TIMEOUT, allow_redirects=False
        ) as response:
            if response.status == 304 and etag:
                return Fetched(None, etag)
            if response.status != 200:
                raise ReleaseSourceError(f"HTTP {response.status}")
            body = bytearray()
            async for chunk in response.content.iter_chunked(65536):
                body += chunk
                if len(body) > _MAX_BYTES:
                    raise ReleaseSourceError("answer too large")
            return Fetched(json.loads(body), response.headers.get("ETag"))
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise ReleaseSourceError(type(err).__name__) from err
