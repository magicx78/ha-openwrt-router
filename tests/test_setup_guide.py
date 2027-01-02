"""The guided router setup, played through against simulated routers.

The flow talks real HTTP to :mod:`setup_guide_kit` on 127.0.0.1. The most
important promise: without the owner's choice "set up the rights" the router
gets no writing call, neither from the dialog nor from the entry setup.
"""

from __future__ import annotations

import json
import re
import ssl
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from options_kit import flat_schema, flat_texts
import pytest

from custom_components.openwrt_router import acl_provisioning
from custom_components.openwrt_router import api as api_module
from custom_components.openwrt_router import config_flow as cf
from custom_components.openwrt_router.acl_provisioning import (
    RPCD_ACL_CONTENT,
    ensure_acl_respecting_offer,
)
from custom_components.openwrt_router.setup_guide import (
    FEATURE_NAMES,
    TypedAddress,
    feature_list,
    missing_features,
    parse_address,
)

from setup_guide_kit import PASSWORD, SimRouter, deployed_acl, running_router

HOST = "127.0.0.1"
_LOGIN = {"username": "root", "password": PASSWORD}


@pytest.fixture
async def guide(monkeypatch):
    """Start the guide against a simulated router; no waiting, no SSH."""
    session = aiohttp.ClientSession()
    monkeypatch.setattr(cf, "async_get_clientsession", lambda _hass: session)
    monkeypatch.setattr(cf, "_validate_host", lambda _host: None)
    monkeypatch.setattr(cf, "_ACL_RECHECK_GRACE_S", 0)
    monkeypatch.setattr(cf, "_ACL_LOGIN_RETRY_DELAY_S", 0)
    monkeypatch.setattr(api_module, "PROBE_TIMEOUT_S", 0.5)
    monkeypatch.setattr(api_module.OpenWrtAPI, "_run_ssh", AsyncMock(return_value=None))
    monkeypatch.setattr(
        api_module.OpenWrtAPI, "probe_lldp", AsyncMock(return_value="unavailable")
    )

    def start(port: int) -> cf.OpenWrtConfigFlow:
        monkeypatch.setattr(api_module, "_PROBE_ATTEMPTS", (("http", port),))
        flow = cf.OpenWrtConfigFlow()
        flow.hass = MagicMock()
        flow.hass.config.language = "de"
        flow.hass.config_entries.async_entries = MagicMock(return_value=[])
        flow.handler = "openwrt_router"
        flow.context = {"source": "user"}
        flow.async_set_unique_id = AsyncMock()
        flow._abort_if_unique_id_configured = MagicMock()
        return flow

    yield start
    await session.close()


async def _to_rights(flow: cf.OpenWrtConfigFlow) -> dict[str, Any]:
    first = await flow.async_step_user({"device_kind": "router_guided"})
    assert first["step_id"] == "guide_address"
    login = await flow.async_step_guide_address({"host": HOST})
    assert login["step_id"] == "guide_login"
    return await flow.async_step_guide_login(dict(_LOGIN))


async def _choose(flow: cf.OpenWrtConfigFlow, shown: Any, choice: str) -> Any:
    """Pick a menu entry the way Home Assistant does."""
    assert shown["type"] == "menu"
    assert choice in shown["menu_options"]
    return await getattr(flow, f"async_step_{choice}")(None)


# --- a router Home Assistant found by itself -----------------------------------


async def test_discovered_router_goes_on_in_the_guide(guide, monkeypatch) -> None:
    """Card, password, rights question; nothing is written before the yes."""
    monkeypatch.setattr(cf, "discoverable_ipv4", lambda ip: ip)
    async with running_router(SimRouter()) as router:
        flow = guide(router.port)
        flow.context = {"source": "integration_discovery"}
        flow._async_in_progress = MagicMock(return_value=[])
        card = await flow.async_step_integration_discovery(
            {"host": HOST, "mac": "02:00:00:00:00:30", "name": "OpenWrt"}
        )
        assert card["step_id"] == "discovery_confirm"
        assert router.calls == [("session", "access")]  # no login by itself
        assert router.logins == []
        wrong = await flow.async_step_discovery_confirm(
            {"username": "root", "password": "wrong"}
        )
        assert wrong["errors"] == {"base": "invalid_auth"}
        menu = await flow.async_step_discovery_confirm(dict(_LOGIN))
        assert menu["type"] == "menu"
        assert "rights_setup" in menu["menu_options"]
        assert router.writes == []
        done = await _choose(flow, menu, "rights_setup")
        assert done["type"] != "abort"
        assert router.acl_text is not None


def _self_signed(
    folder: Path, *, address: str = HOST, valid_days: int = 1
) -> ssl.SSLContext:
    """A certificate for HOST as OpenWrt makes its own: nobody vouches for it."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "OpenWrt")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - timedelta(days=9))
        .not_valid_after(now + timedelta(days=valid_days))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ip_address(address))]), False
        )
        .sign(key, hashes.SHA256())
    )
    pem = folder / "router.pem"
    pem.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        + cert.public_bytes(serialization.Encoding.PEM)
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(pem)
    return context


async def test_certificate_check_keeps_the_password_back(
    guide, monkeypatch, tmp_path
) -> None:
    """Found over HTTPS, set by hand: a foreign certificate gets no login."""
    monkeypatch.setattr(cf, "discoverable_ipv4", lambda ip: ip)
    async with running_router(SimRouter(), _self_signed(tmp_path)) as router:
        flow = guide(router.port)
        monkeypatch.setattr(
            api_module, "_PROBE_ATTEMPTS", (("https-insecure", router.port),)
        )
        flow.context = {"source": "integration_discovery"}
        flow._async_in_progress = MagicMock(return_value=[])
        card = await flow.async_step_integration_discovery(
            {"host": HOST, "mac": "02:00:00:00:00:30", "name": "OpenWrt"}
        )
        assert card["description_placeholders"]["address"] == (
            f"https://{HOST}:{router.port}"
        )
        form = await flow.async_step_discovery_confirm(
            {"connection": "manual", "username": "root", "password": ""}
        )
        assert form["step_id"] == "router"
        by_hand = {**_LOGIN, "host": HOST, "port": router.port, "protocol": "https"}
        refused = await flow.async_step_router(by_hand)
        assert refused["errors"] == {"base": "certificate_rejected"}
        assert router.logins == []
        # the same router without the check: the login arrives
        menu = await flow.async_step_router({**by_hand, "protocol": "https-insecure"})
        assert menu["type"] == "menu"
        assert router.logins != []


_TEXTS = ["strings", "translations/en", "translations/de"]


def _texts(name: str) -> dict[str, Any]:
    root = Path(cf.__file__).parent
    return json.loads((root / f"{name}.json").read_text(encoding="utf-8"))


def _fields(form: Any) -> dict[str, Any]:
    return {str(key): key for key in form["data_schema"].schema}


async def _to_login(flow: cf.OpenWrtConfigFlow) -> Any:
    form = await flow.async_step_guide_address({"host": HOST})
    assert form["step_id"] == "guide_login"
    return form


def _by_hand(router: SimRouter, protocol: str = "https") -> dict[str, Any]:
    return {**_LOGIN, "host": HOST, "port": router.port, "protocol": protocol}


@pytest.mark.parametrize("tls", [False, True])
async def test_login_step_names_the_connection_first(
    guide, monkeypatch, tmp_path, tls
) -> None:
    """Target, port and protection are on the form before anything is sent."""
    context = _self_signed(tmp_path) if tls else None
    async with running_router(SimRouter(), context) as router:
        flow = guide(router.port)
        protocol = "https-insecure" if tls else "http"
        monkeypatch.setattr(api_module, "_PROBE_ATTEMPTS", ((protocol, router.port),))
        form = await _to_login(flow)
        assert router.logins == []
        scheme, found = ("https", "found_https") if tls else ("http", "found_http")

        def check(shown: Any) -> None:
            assert shown["step_id"] == "guide_login"
            assert shown["description_placeholders"] == {
                "address": f"{scheme}://{HOST}:{router.port}",
                "port": str(router.port),
            }
            fields = _fields(shown)
            assert list(fields) == ["connection", "username", "password"]
            assert fields["connection"].default() == found
            config = shown["data_schema"].schema[fields["connection"]].config
            assert config["options"] == [found, "manual"]
            assert fields["password"].default() == ""

        check(form)
        # said again after every kind of failure, and never another connection
        wrong = await flow.async_step_guide_login({"username": "root", "password": "x"})
        assert wrong["errors"] == {"base": "invalid_auth"}
        check(wrong)
        with patch.object(
            api_module.OpenWrtAPI,
            "test_connection",
            AsyncMock(side_effect=api_module.OpenWrtTimeoutError("slow")),
        ):
            slow = await flow.async_step_guide_login(dict(_LOGIN))
        assert slow["errors"] == {"base": "timeout"}
        check(slow)
        menu = await flow.async_step_guide_login({**_LOGIN, "connection": found})
        assert menu["type"] == "menu"
        assert flow._user_data["protocol"] == protocol


async def test_login_step_leads_to_the_full_form(guide) -> None:
    """ "Set it yourself": the certificate check is preset, nothing is sent."""
    async with running_router(SimRouter()) as router:
        flow = guide(router.port)
        await _to_login(flow)
        form = await flow.async_step_guide_login(
            {"connection": "manual", "username": "admin", "password": "typed"}
        )
        assert form["step_id"] == "router"
        assert not form["errors"]
        fields = _fields(form)
        assert {
            key: fields[key].default()
            for key in ("host", "port", "protocol", "username")
        } == {"host": HOST, "port": 443, "protocol": "https", "username": "admin"}
        assert "typed" not in repr((form, flow._guide))
        assert router.logins == []


@pytest.mark.parametrize("name", _TEXTS)
def test_login_step_texts(name) -> None:
    texts = _texts(name)
    step = texts["config"]["step"]["guide_login"]
    assert "{address}" in step["description"]
    assert "{port}" in step["description"]
    assert set(step["data"]) == {"connection", "username", "password"}
    assert set(step["data_description"]) == set(step["data"])
    assert set(texts["selector"]["connection"]["options"]) == {
        "found_http",
        "found_https",
        "manual",
    }
    errors = texts["config"]["error"]
    assert errors["certificate_rejected"] != errors["cannot_connect"]


@pytest.mark.parametrize(
    ("trusted", "certificate"),
    [
        (False, {}),
        (True, {"valid_days": -1}),
        (True, {"address": "192.0.2.1"}),
    ],
    ids=["unknown issuer", "expired", "other address"],
)
async def test_rejected_certificate_is_named(
    guide, monkeypatch, tmp_path, trusted, certificate
) -> None:
    """Its own message, no login, and no way around the check by itself."""
    context = _self_signed(tmp_path, **certificate)
    if trusted:
        trust = ssl.create_default_context(cafile=tmp_path / "router.pem")
        monkeypatch.setattr(cf, "ssl_context_for_protocol", lambda _protocol: trust)
    async with running_router(SimRouter(), context) as router:
        flow = guide(router.port)
        for _attempt in range(2):
            refused = await flow.async_step_router(_by_hand(router))
            assert refused["step_id"] == "router"
            assert refused["errors"] == {"base": "certificate_rejected"}
            fields = _fields(refused)
            assert fields["protocol"].default() == "https"
            assert PASSWORD not in repr(
                [str(key.default) for key in fields.values()]
            )  # typed again, never filled in
        assert router.logins == []
        assert router.calls == []


async def test_trusted_certificate_lets_the_login_through(
    guide, monkeypatch, tmp_path
) -> None:
    context = _self_signed(tmp_path)
    trust = ssl.create_default_context(cafile=tmp_path / "router.pem")
    monkeypatch.setattr(cf, "ssl_context_for_protocol", lambda _protocol: trust)
    async with running_router(SimRouter(), context) as router:
        flow = guide(router.port)
        menu = await flow.async_step_router(_by_hand(router))
        assert menu["type"] == "menu"
        assert flow._user_data["protocol"] == "https"


async def test_other_failures_do_not_blame_the_certificate(guide) -> None:
    """HTTPS to a plain HTTP port, and nobody listening."""
    async with running_router(SimRouter()) as router:
        flow = guide(router.port)
        no_tls = await flow.async_step_router(_by_hand(router))
        assert no_tls["errors"] == {"base": "cannot_connect"}
        assert router.logins == []
    gone = await flow.async_step_router(_by_hand(router))
    assert gone["errors"] == {"base": "cannot_connect"}


@pytest.mark.parametrize("protocol", ["https", "http"])
async def test_certificate_error_only_when_it_stopped_the_login(protocol) -> None:
    """Over HTTP a redirect can end at a bad certificate: by then the
    password is out, so the message that says otherwise must not come."""
    rejected = aiohttp.ClientConnectorCertificateError(
        MagicMock(), ssl.SSLCertVerificationError("self-signed certificate")
    )
    api = api_module.OpenWrtAPI(
        host="router.lan",
        port=443,
        username="root",
        password=PASSWORD,
        session=_failing_session(rejected),
        protocol=protocol,
    )
    # still a connection error for everybody who does not ask for more
    with pytest.raises(api_module.OpenWrtConnectionError) as caught:
        await api.test_connection()
    assert (caught.type is api_module.OpenWrtCertificateError) is (protocol == "https")


@pytest.mark.parametrize("name", _TEXTS)
async def test_the_full_form_names_every_protocol(guide, name) -> None:
    """In the language of the user, not German for everybody."""
    form = await guide(1).async_step_router()
    keys = {str(k): k for k in form["data_schema"].schema}
    config = form["data_schema"].schema[keys["protocol"]].config
    assert config["options"] == ["https", "https-insecure", "http"]
    assert keys["protocol"].default() == "https-insecure"
    labels = _texts(name)["selector"][config["translation_key"]]["options"]
    assert set(labels) == set(config["options"])
    assert ("nicht verschlüsselt" if name.endswith("de") else "not encrypted") in (
        labels["http"]
    )


# --- the whole way -----------------------------------------------------------


async def test_with_rights_setup(guide) -> None:
    async with running_router(SimRouter()) as router:
        flow = guide(router.port)
        menu = await _to_rights(flow)
        assert menu["step_id"] == "rights_missing"
        assert router.writes == []  # up to here only reads

        done = await _choose(flow, menu, "rights_setup")
        assert (done["type"], done["step_id"]) == ("form", "finish")
        assert "❌" not in done["description_placeholders"]["features"]
        assert deployed_acl(router) == RPCD_ACL_CONTENT

        entry = await flow.async_step_finish({})
    assert entry["type"] == "create_entry"
    assert entry["title"] == "sim-router"
    assert entry["data"] == {
        "host": HOST,
        "port": router.port,
        "protocol": "http",
        **_LOGIN,
    }
    assert entry["options"] == {}


@pytest.mark.parametrize(
    ("rights", "step"), [(False, "rights_missing"), (True, "rights_ok")]
)
async def test_without_rights_setup_nothing_is_written(guide, rights, step) -> None:
    async with running_router(SimRouter(rights=rights)) as router:
        flow = guide(router.port)
        menu = await _to_rights(flow)
        assert menu["step_id"] == step
        entry = await _choose(flow, menu, "finish_unchanged")
        assert entry["options"] == {"acl_auto_deploy": False}
        assert router.writes == []


async def test_entry_setup_respects_the_choice(guide) -> None:
    """The start of the entry only reads the file when writing is off."""
    async with running_router(SimRouter(rights=True)) as router:
        flow = guide(router.port)
        await _to_rights(flow)
        api = flow._router_api()
        await api.login()
        seen: list[Any] = []
        assert not await ensure_acl_respecting_offer(
            api, observe=seen.append, allow_write=False
        )
        assert (seen[0].reason, seen[0].written) == ("write_off", False)
        assert router.writes == []
        assert await ensure_acl_respecting_offer(api) is True
        assert router.writes == [("file", "write"), ("file", "exec")]


@pytest.mark.parametrize("stored", [None, True, False])
async def test_async_setup_entry_passes_the_option(stored) -> None:
    from custom_components.openwrt_router import async_setup_entry

    from test_init import _make_entry, _make_hass

    entry = _make_entry()
    entry.options = {} if stored is None else {"acl_auto_deploy": stored}
    ensure = AsyncMock(return_value=False)
    coordinator = MagicMock(router_info={})
    coordinator.async_config_entry_first_refresh = AsyncMock()
    base = "custom_components.openwrt_router"
    with (
        patch(f"{base}.async_get_clientsession"),
        patch(
            f"{base}.OpenWrtAPI", return_value=AsyncMock(reset_acl_blocked=MagicMock())
        ),
        patch(f"{base}.OpenWrtCoordinator", return_value=coordinator),
        patch.object(acl_provisioning, "ensure_acl_respecting_offer", ensure),
    ):
        assert await async_setup_entry(_make_hass(), entry)
    assert ensure.await_args.kwargs.get("allow_write", True) is (stored is not False)


# --- rights: the ways it can go wrong ----------------------------------------


async def test_router_without_wifi_is_not_an_error(guide) -> None:
    async with running_router(SimRouter(rights=True, wifi=False)) as router:
        flow = guide(router.port)
        menu = await _to_rights(flow)
        assert menu["step_id"] == "rights_partial"
        after = await _choose(flow, menu, "rights_setup")
        # the file is there, the Wi-Fi rows stay missing: said as such
        assert after["step_id"] == "rights_unchanged"
        entry = await _choose(flow, after, "finish")
        assert entry["options"] == {}


async def test_wifi_switched_off_is_not_counted_as_missing(guide) -> None:
    """The radios are off: the list says so, and the rights are complete."""
    async with running_router(SimRouter(radio_off=True)) as router:
        flow = guide(router.port)
        menu = await _to_rights(flow)
        done = await _choose(flow, menu, "rights_setup")
    assert (done["type"], done["step_id"]) == ("form", "finish")
    features = done["description_placeholders"]["features"]
    assert "ℹ️ Verbundene WLAN-Geräte" in features
    assert "❌" not in features


async def test_refused_write_offers_a_way_on(guide) -> None:
    async with running_router(SimRouter(write_allowed=False)) as router:
        flow = guide(router.port)
        menu = await _to_rights(flow)
        failed = await _choose(flow, menu, "rights_setup")
        assert failed["step_id"] == "rights_failed"
        manual = await _choose(flow, failed, "rights_manual")
        commands = manual["description_placeholders"]["commands"]
        text = commands.split("<<'EOF'\n")[1].split("\nEOF")[0]
        assert json.loads(text) == RPCD_ACL_CONTENT
        # the owner ran the commands by hand
        router.acl_text, router.rights = text, True
        assert (await flow.async_step_rights_manual({}))["step_id"] == "rights_ok"


async def test_router_gone_during_the_check(guide) -> None:
    async with running_router(SimRouter(rights=True)) as router:
        flow = guide(router.port)
        await _to_rights(flow)
    menu = await flow.async_step_checklist()
    assert menu["step_id"] == "rights_unreachable"
    assert menu["menu_options"] == ["checklist", "finish_unchanged"]


# --- login -------------------------------------------------------------------


async def test_wrong_password(guide) -> None:
    async with running_router(SimRouter()) as router:
        flow = guide(router.port)
        await flow.async_step_guide_address({"host": HOST})
        assert router.logins == []  # finding the router sends no credentials
        again = await flow.async_step_guide_login(
            {"username": "admin", "password": "x"}
        )
    assert again["step_id"] == "guide_login"
    assert again["errors"] == {"base": "invalid_auth"}
    keys = {str(k): k for k in flat_schema(again["data_schema"])}
    assert keys["username"].default() == "admin"


async def test_broken_login_service(guide) -> None:
    async with running_router(SimRouter(broken_rpcd=True)) as router:
        flow = guide(router.port)
        await flow.async_step_guide_address({"host": HOST})
        again = await flow.async_step_guide_login(dict(_LOGIN))
    assert again["errors"] == {"base": "router_service"}


# --- address -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("page", "step"),
    [("no_ubus", "guide_no_ubus"), ("other", "guide_other_device")],
)
async def test_web_page_but_no_ubus(guide, page, step) -> None:
    async with running_router(SimRouter(page=page)) as router:
        flow = guide(router.port)
        menu = await flow.async_step_guide_address({"host": HOST})
        assert menu["step_id"] == step
        router.page = "openwrt"  # package installed, "try again"
        assert (await _choose(flow, menu, "guide_check"))["step_id"] == "guide_login"


async def test_nothing_listens(guide) -> None:
    async with running_router(SimRouter()) as router:
        port = router.port
    flow = guide(port)
    menu = await flow.async_step_guide_address({"host": HOST})
    assert menu["step_id"] == "guide_closed"
    # by hand: the address is kept
    form = await _choose(flow, menu, "router")
    assert {str(k): k for k in flat_schema(form["data_schema"])}[
        "host"
    ].default() == HOST


def _failing_session(error: Exception) -> MagicMock:
    return MagicMock(post=MagicMock(side_effect=error))


@pytest.mark.parametrize(
    ("error", "state"),
    [
        (TimeoutError(), "no_answer"),
        (
            aiohttp.ClientConnectorError(MagicMock(), OSError(113, "no route")),
            "no_answer",
        ),
        (
            aiohttp.ClientConnectorError(MagicMock(), ConnectionRefusedError()),
            "closed",
        ),
        (
            aiohttp.ClientConnectorDNSError(MagicMock(), OSError(-2, "unknown")),
            "name_unknown",
        ),
        (aiohttp.ServerDisconnectedError(), "closed"),
    ],
)
async def test_failures_are_told_apart(error, state) -> None:
    check = await api_module.async_check_address(_failing_session(error), "router.lan")
    assert (check.state, check.protocol, check.port) == (state, None, None)


async def test_unknown_name_is_a_field_error(guide, monkeypatch) -> None:
    flow = guide(1)
    monkeypatch.setattr(
        cf,
        "async_check_address",
        AsyncMock(return_value=api_module.AddressCheck("name_unknown")),
    )
    form = await flow.async_step_guide_address({"host": "routr.lan"})
    assert form["step_id"] == "guide_address"
    assert form["errors"] == {"host": "name_unknown"}


async def test_known_router_aborts_before_any_request(guide) -> None:
    flow = guide(1)
    entry = MagicMock(source="user", entry_id="e1", data={"host": HOST})
    flow.hass.config_entries.async_entries = MagicMock(return_value=[entry])
    result = await flow.async_step_guide_address({"host": HOST})
    assert (result["type"], result["reason"]) == ("abort", "already_configured")


async def test_unusual_port_opens_the_full_form(guide) -> None:
    form = await guide(1).async_step_guide_address({"host": "http://router.lan:8080/"})
    assert form["step_id"] == "router"
    defaults = {
        str(k): k.default()
        for k in flat_schema(form["data_schema"])
        if str(k) != "password"
    }
    assert defaults == {
        "host": "router.lan",
        "port": 8080,
        "protocol": "http",
        "username": "root",
    }


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("192.168.1.1", TypedAddress("192.168.1.1")),
        ("  http://192.168.1.1/cgi-bin/luci/ ", TypedAddress("192.168.1.1")),
        ("https://Router.LAN:443", TypedAddress("router.lan")),
        ("root:pw@192.168.1.1", TypedAddress("192.168.1.1")),
        ("router.lan:8443", TypedAddress("router.lan", 8443, "https-insecure")),
        ("192.168.1.1:8080", TypedAddress("192.168.1.1", 8080, "http")),
        ("", None),
        ("ftp://192.168.1.1", None),
        ("192.168.1.1:99999", None),
        ("http://[fd00::1]/", None),
        ("fd00::1", None),
    ],
)
def test_parse_address(typed, expected) -> None:
    assert parse_address(typed) == expected


# --- texts -------------------------------------------------------------------


def test_feature_names_follow_the_language() -> None:
    assert "Auslastung" in feature_list({}, "de-CH")
    assert "Load" in feature_list({}, "fr")
    assert feature_list(dict.fromkeys(FEATURE_NAMES, True), "en").count("✅") == 9
    # a missing lldpd is information, not a failure
    everything_else = {c: c != "lldp_neighbors" for c in FEATURE_NAMES}
    assert "❌" not in feature_list(everything_else, "en")


def test_no_wifi_is_no_missing_right() -> None:
    """Wi-Fi switched off on the router: nobody can be connected."""
    caps = {c: c != "hostapd_clients" for c in FEATURE_NAMES}
    assert missing_features(caps) == {"hostapd_clients"}
    assert "- ❌ Verbundene WLAN-Geräte\n" in feature_list(caps, "de")
    caps["no_wifi"] = True
    assert missing_features(caps) == frozenset()
    assert "- ℹ️ Verbundene WLAN-Geräte (das WLAN" in feature_list(caps, "de")
    assert "- ℹ️ Connected Wi-Fi devices (the Wi-Fi" in feature_list(caps, "en")
    # it explains nothing else
    caps["iwinfo"] = False
    assert missing_features(caps) == {"iwinfo"}


@pytest.mark.parametrize("model", ["AVM FRITZ!Box 7580", "Sim (v1) [x] *y*"])
def test_the_dialog_keeps_the_exclamation_mark(model: str) -> None:
    from custom_components.openwrt_router.config_flow import _plain

    assert _plain(model) == model.translate(str.maketrans("", "", "()[]*"))


_MENUS = {
    "guide_no_answer": {"guide_check", "guide_address", "router"},
    "guide_closed": {"guide_check", "guide_address", "router"},
    "guide_no_ubus": {"guide_check", "guide_address", "router"},
    "guide_other_device": {"guide_check", "guide_address", "router"},
    "rights_ok": {"rights_setup", "finish_unchanged"},
    "rights_partial": {
        "rights_setup",
        "finish_unchanged",
        "checklist",
        "rights_manual",
    },
    "rights_missing": {
        "rights_setup",
        "finish_unchanged",
        "checklist",
        "rights_manual",
    },
    "rights_unreachable": {"checklist", "rights_setup", "finish", "finish_unchanged"},
    "rights_failed": {"rights_setup", "rights_manual", "finish_unchanged"},
    "rights_unchanged": {"finish", "checklist", "rights_manual"},
    "settings_review": {"settings_apply", "settings_from"},
}
_FORMS = {"guide_address", "guide_login", "rights_manual", "finish"}
_FORMS |= {"settings_from", "reconfigure"}


@pytest.mark.parametrize("name", ["strings", "translations/en", "translations/de"])
def test_every_step_has_texts(name) -> None:
    root = Path(cf.__file__).parent
    texts = json.loads((root / f"{name}.json").read_text(encoding="utf-8"))
    config = texts["config"]
    for step, choices in _MENUS.items():
        assert set(config["step"][step]["menu_options"]) == choices, step
        assert hasattr(cf.OpenWrtConfigFlow, f"async_step_{step}"), step
        for choice in choices:
            assert hasattr(cf.OpenWrtConfigFlow, f"async_step_{choice}"), choice
    for step in _MENUS.keys() | _FORMS:
        text = config["step"][step]
        assert text["title"] and text["description"]
        known = {"host", "example", "packages", "commands", "address", "port"}
        known |= {"name", "model", "system", "features", "acl_path"}
        known |= {"source", "settings"}
        used = set(re.findall(r"{(\w+)}", text["title"] + text["description"]))
        assert used <= known, step
    assert {"name_unknown", "router_service"} <= set(config["error"])
    assert config["create_entry"]["router_added"]
    assert "acl_auto_deploy" in flat_texts(texts["options"]["step"]["init"])["data"]


# --- a router without a password ---------------------------------------------


async def test_router_with_password_is_not_asked(guide) -> None:
    """The probe is one refused login; the usual rights step follows."""
    async with running_router(SimRouter()) as router:
        flow = guide(router.port)
        menu = await _to_rights(flow)
        assert menu["step_id"] == "rights_missing"
        assert router.writes == []
        assert router.password == PASSWORD


async def test_new_router_gets_a_password(guide) -> None:
    """Empty field, warning, new password typed twice: set, proven, stored."""
    async with running_router(SimRouter(password=None)) as router:
        flow = guide(router.port)
        await flow.async_step_user({"device_kind": "router_guided"})
        await flow.async_step_guide_address({"host": HOST})
        warn = await flow.async_step_guide_login({"username": "root", "password": ""})
        assert (warn["type"], warn["step_id"]) == ("menu", "no_password")
        assert warn["menu_options"][0] == "password_set"
        assert router.writes == []  # the warning itself changes nothing

        form = await _choose(flow, warn, "password_set")
        assert form["step_id"] == "password_set"
        for new, repeat, error in (
            ("kurz", "kurz", "password_short"),
            ("drei Wörter hier", "drei Woerter hier", "password_mismatch"),
            ("1234567890", "1234567890", "password_simple"),
            ("aaaaaaaaaaaa", "aaaaaaaaaaaa", "password_simple"),
        ):
            refused = await flow.async_step_password_set(
                {"new_password": new, "new_password_repeat": repeat}
            )
            assert refused["errors"] == {"base": error}
        assert router.writes == []
        assert router.password is None

        good = "Apfel Lampe Fahrrad 7"
        menu = await flow.async_step_password_set(
            {"new_password": good, "new_password_repeat": good}
        )
        assert menu["step_id"] == "rights_missing"
        assert router.password == good
        assert router.writes == [("luci", "setPassword")]

        entry = await _choose(flow, menu, "finish_unchanged")
    assert entry["type"] == "create_entry"
    assert entry["data"]["password"] == good


async def test_password_the_router_did_not_keep(guide) -> None:
    """The router says no: an error, and the entry keeps what was typed."""
    async with running_router(SimRouter(password=None, keeps_password=False)) as router:
        flow = guide(router.port)
        await flow.async_step_user({"device_kind": "router_guided"})
        await flow.async_step_guide_address({"host": HOST})
        warn = await flow.async_step_guide_login({"username": "root", "password": "x"})
        await _choose(flow, warn, "password_set")
        good = "Apfel Lampe Fahrrad 7"
        shown = await flow.async_step_password_set(
            {"new_password": good, "new_password_repeat": good}
        )
        assert shown["step_id"] == "password_set"
        assert shown["errors"] == {"base": "password_not_set"}
        assert flow._user_data["password"] == "x"


async def test_password_set_in_the_browser(guide) -> None:
    """ "I did it myself": refused while the router is open, fine afterwards."""
    async with running_router(SimRouter(password=None)) as router:
        flow = guide(router.port)
        await flow.async_step_user({"device_kind": "router_guided"})
        await flow.async_step_guide_address({"host": HOST})
        warn = await flow.async_step_guide_login({"username": "root", "password": ""})
        form = await _choose(flow, warn, "password_done")
        assert form["step_id"] == "password_done"
        still = await flow.async_step_password_done({"password": "mine"})
        assert still["errors"] == {"base": "password_still_missing"}

        router.password = "mine in the browser"
        wrong = await flow.async_step_password_done({"password": "typo"})
        assert wrong["errors"] == {"base": "invalid_auth"}
        menu = await flow.async_step_password_done({"password": router.password})
        assert menu["step_id"] == "rights_missing"
        assert flow._user_data["password"] == "mine in the browser"
        assert router.writes == []


async def test_going_on_without_a_password_is_a_choice(guide) -> None:
    async with running_router(SimRouter(password=None)) as router:
        flow = guide(router.port)
        await flow.async_step_user({"device_kind": "router_guided"})
        await flow.async_step_guide_address({"host": HOST})
        warn = await flow.async_step_guide_login({"username": "root", "password": ""})
        assert warn["menu_options"][-1] == "password_skip"
        menu = await _choose(flow, warn, "password_skip")
        assert menu["step_id"] == "rights_missing"
        assert router.writes == []


async def test_hand_filled_form_warns_too(guide) -> None:
    """The form for experienced users ends in the same warning."""
    async with running_router(SimRouter(password=None)) as router:
        flow = guide(router.port)
        warn = await flow.async_step_router(
            {
                "host": HOST,
                "port": router.port,
                "protocol": "http",
                "username": "root",
                "password": "anything",
            }
        )
        assert (warn["type"], warn["step_id"]) == ("menu", "no_password")


def test_new_steps_have_texts_in_both_languages() -> None:
    base = Path(cf.__file__).parent
    for name in ("strings.json", "translations/de.json", "translations/en.json"):
        texts = json.loads((base / name).read_text(encoding="utf-8"))["config"]
        menu = texts["step"]["no_password"]["menu_options"]
        assert set(menu) == {"password_set", "password_done", "password_skip"}
        for step in ("password_set", "password_done"):
            assert texts["step"][step]["title"]
        for error in (
            "password_short",
            "password_mismatch",
            "password_simple",
            "password_not_set",
            "password_still_missing",
        ):
            assert texts["error"][error]


async def test_password_that_was_set_although_the_answer_was_lost(guide) -> None:
    """The router took the password, only its answer failed: that counts as set."""
    async with running_router(SimRouter(password=None, loses_answer=True)) as router:
        flow = guide(router.port)
        await flow.async_step_user({"device_kind": "router_guided"})
        await flow.async_step_guide_address({"host": HOST})
        warn = await flow.async_step_guide_login({"username": "root", "password": ""})
        await _choose(flow, warn, "password_set")
        good = "Apfel Lampe Fahrrad 7"
        menu = await flow.async_step_password_set(
            {"new_password": good, "new_password_repeat": good}
        )
        assert menu["step_id"] == "rights_missing"
        assert router.password == good
        assert flow._user_data["password"] == good


async def test_failed_password_can_be_tried_again(guide) -> None:
    """Refused the first time, kept the second: the second try succeeds."""
    async with running_router(SimRouter(password=None, keeps_password=False)) as router:
        flow = guide(router.port)
        await flow.async_step_user({"device_kind": "router_guided"})
        await flow.async_step_guide_address({"host": HOST})
        warn = await flow.async_step_guide_login({"username": "root", "password": ""})
        await _choose(flow, warn, "password_set")
        good = "Apfel Lampe Fahrrad 7"
        typed = {"new_password": good, "new_password_repeat": good}
        first = await flow.async_step_password_set(dict(typed))
        assert first["errors"] == {"base": "password_not_set"}
        router.keeps_password = True
        menu = await flow.async_step_password_set(dict(typed))
        assert menu["step_id"] == "rights_missing"
        assert flow._user_data["password"] == good
