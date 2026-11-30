"""The test suite never sends UDP to a real address (see conftest.py).

The TCP guard only covers ``connect``. UDP needs no connect: ``sendto`` and
``sendmsg`` carry the address themselves, so a test (or a library such as an
SNMP client) could reach a real device without ever calling ``connect``.

Every test that expects a block also replaces conftest's saved *real* send
functions with recorders, so even if the guard were broken no datagram would
leave this machine; the test then fails because nothing was blocked.
"""

from __future__ import annotations

import asyncio
import socket
from typing import Any

import conftest
import pytest
from conftest import RealNetworkBlockedError

# Not the owner's network (10.10.10.x); port 9 is "discard".
FAR = ("10.255.255.1", 9)
FAR6 = ("fd00::1", 9)


@pytest.fixture
def no_real_send(monkeypatch):
    """Record instead of send for every real send function the guard wraps."""
    sent: list[tuple[str, Any]] = []

    def _recorder(name: str):
        real = getattr(conftest, name)

        def _fake(*args, **kwargs):
            sock = args[0] if args else None
            if isinstance(sock, socket.socket) and sock.family not in (
                socket.AF_INET,
                socket.AF_INET6,
            ):
                # asyncio's self-pipe (a unix socketpair) must keep working.
                return real(*args, **kwargs)
            sent.append((name, args))
            return 0

        return _fake

    for name in (
        "_REAL_SOCK_SENDTO",
        "_REAL_SOCK_SENDMSG",
        "_REAL_SOCK_SEND",
        "_REAL_SOCK_SENDALL",
        "_REAL_GETADDRINFO",
    ):
        monkeypatch.setattr(conftest, name, _recorder(name))  # raises if missing
    return sent


def _udp(family: int = socket.AF_INET) -> socket.socket:
    return socket.socket(family, socket.SOCK_DGRAM)


def test_sendto_to_10_x_is_refused(network_stub, no_real_send):
    with _udp() as sock, pytest.raises(RealNetworkBlockedError) as err:
        sock.sendto(b"x", FAR)
    assert "socket.sendto" in str(err.value)
    assert "test_sendto_to_10_x_is_refused" in str(err.value)
    assert no_real_send == []
    assert len(network_stub.violations) == 1
    network_stub.violations.clear()  # provoked on purpose


def test_sendto_with_flags_to_10_x_is_refused(network_stub, no_real_send):
    with _udp() as sock, pytest.raises(RealNetworkBlockedError):
        sock.sendto(b"x", 0, FAR)
    assert no_real_send == []
    network_stub.violations.clear()


def test_sendmsg_to_10_x_is_refused(network_stub, no_real_send):
    with _udp() as sock, pytest.raises(RealNetworkBlockedError) as err:
        sock.sendmsg([b"x"], [], 0, FAR)
    assert "socket.sendmsg" in str(err.value)
    assert no_real_send == []
    network_stub.violations.clear()


def test_sendto_ipv6_non_loopback_is_refused(network_stub, no_real_send):
    if not socket.has_ipv6:
        pytest.skip("no IPv6 in this Python build")
    with _udp(socket.AF_INET6) as sock, pytest.raises(RealNetworkBlockedError):
        sock.sendto(b"x", FAR6)
    assert no_real_send == []
    network_stub.violations.clear()


def test_sendto_hostname_is_refused(network_stub, no_real_send):
    # A real hostname would need DNS, which is not allowed either.
    with _udp() as sock, pytest.raises(RealNetworkBlockedError):
        sock.sendto(b"x", ("switch.example", 161))
    assert no_real_send == []
    network_stub.violations.clear()


def test_connected_udp_socket_is_refused(network_stub, no_real_send):
    # connect() on UDP sends nothing, but it is the door to send(): blocked.
    with _udp() as sock, pytest.raises(RealNetworkBlockedError):
        sock.connect(FAR)
    network_stub.violations.clear()


def test_send_on_udp_socket_connected_around_the_guard_is_refused(
    network_stub, no_real_send
):
    # A UDP socket that got its peer without the guarded connect (here: the
    # saved real connect; in real life e.g. an inherited file descriptor).
    with _udp() as sock:
        try:
            conftest._REAL_SOCK_CONNECT(sock, FAR)  # UDP connect: no packet
        except OSError:
            pytest.skip("no route to 10.x on this machine (offline sandbox)")
        with pytest.raises(RealNetworkBlockedError) as err:
            sock.send(b"x")
        with pytest.raises(RealNetworkBlockedError):
            sock.sendmsg([b"x"])
        with pytest.raises(RealNetworkBlockedError) as err_all:
            sock.sendall(b"x")
    assert "socket.send" in str(err.value)
    assert "socket.sendall" in str(err_all.value)
    assert no_real_send == []
    network_stub.violations.clear()


async def test_asyncio_datagram_remote_addr_is_refused(network_stub, no_real_send):
    loop = asyncio.get_running_loop()
    with pytest.raises(RealNetworkBlockedError):
        await loop.create_datagram_endpoint(asyncio.DatagramProtocol, remote_addr=FAR)
    assert no_real_send == []
    network_stub.violations.clear()


async def test_asyncio_transport_sendto_is_refused_even_if_swallowed(
    network_stub, no_real_send
):
    # The datagram transport swallows the error (fatal-error path); the
    # violation list still records it, so the test would fail at teardown.
    loop = asyncio.get_running_loop()
    transport, _proto = await loop.create_datagram_endpoint(
        asyncio.DatagramProtocol, local_addr=("127.0.0.1", 0)
    )
    try:
        transport.sendto(b"x", FAR)
        await asyncio.sleep(0)
    finally:
        transport.close()
    assert no_real_send == []
    assert len(network_stub.violations) == 1
    assert "socket.sendto" in network_stub.violations[0]
    network_stub.violations.clear()


async def test_loop_sock_sendto_is_refused(network_stub, no_real_send):
    loop = asyncio.get_running_loop()
    with _udp() as sock:
        sock.setblocking(False)
        with pytest.raises(RealNetworkBlockedError):
            await loop.sock_sendto(sock, b"x", FAR)
    assert no_real_send == []
    network_stub.violations.clear()


def test_getaddrinfo_of_a_real_host_name_is_refused(network_stub, no_real_send):
    with pytest.raises(RealNetworkBlockedError) as err:
        socket.getaddrinfo("switch.example", 161, type=socket.SOCK_DGRAM)
    assert "getaddrinfo" in str(err.value)
    assert no_real_send == []  # the real resolver was never asked
    network_stub.violations.clear()


async def test_datagram_endpoint_with_host_name_is_refused_before_dns(
    network_stub, no_real_send
):
    loop = asyncio.get_running_loop()
    with pytest.raises(RealNetworkBlockedError):
        await loop.create_datagram_endpoint(
            asyncio.DatagramProtocol, remote_addr=("switch.example", 161)
        )
    with pytest.raises(RealNetworkBlockedError):
        await loop.getaddrinfo("switch.example", 161)
    assert no_real_send == []
    assert len(network_stub.violations) == 2
    network_stub.violations.clear()


@pytest.mark.parametrize(
    "host", ["localhost", "LOCALHOST", "127.0.0.1", "::1", "10.255.255.1", None, ""]
)
def test_getaddrinfo_of_loopback_names_and_ip_literals_works(network_stub, host):
    # IP literals need no DNS (a send to a real one is blocked by the send guard).
    try:
        infos = socket.getaddrinfo(host, 9, type=socket.SOCK_DGRAM)
    except socket.gaierror:
        pytest.skip("this machine cannot resolve that family")
    assert infos
    assert network_stub.violations == []


# --- Loopback and unix sockets stay allowed -------------------------------------------


def _receiver(family: int = socket.AF_INET, host: str = "127.0.0.1") -> socket.socket:
    rx = socket.socket(family, socket.SOCK_DGRAM)
    rx.bind((host, 0))
    rx.settimeout(2)
    return rx


def test_sendto_loopback_works(network_stub):
    with _receiver() as rx, _udp() as tx:
        tx.sendto(b"ping", rx.getsockname())
        assert rx.recv(16) == b"ping"
        tx.sendto(b"pong", 0, rx.getsockname())
        assert rx.recv(16) == b"pong"
    assert network_stub.violations == []


def test_sendto_localhost_name_works(network_stub):
    with _receiver() as rx, _udp() as tx:
        tx.sendto(b"ping", ("localhost", rx.getsockname()[1]))
        assert rx.recv(16) == b"ping"
    assert network_stub.violations == []


def test_sendmsg_and_connected_send_loopback_work(network_stub):
    with _receiver() as rx, _udp() as tx:
        tx.sendmsg([b"a", b"b"], [], 0, rx.getsockname())
        assert rx.recv(16) == b"ab"
        tx.connect(rx.getsockname())
        tx.send(b"c")
        assert rx.recv(16) == b"c"
        tx.sendmsg([b"d"])
        assert rx.recv(16) == b"d"
        tx.sendall(b"e")
        assert rx.recv(16) == b"e"
    assert network_stub.violations == []


def test_ipv6_loopback_works(network_stub):
    try:
        rx = _receiver(socket.AF_INET6, "::1")
    except OSError:
        pytest.skip("no IPv6 loopback on this machine")
    with rx, _udp(socket.AF_INET6) as tx:
        tx.sendto(b"six", rx.getsockname()[:2])
        assert rx.recv(16) == b"six"
    assert network_stub.violations == []


def test_unix_datagram_socketpair_works(network_stub):
    a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
    with a, b:
        a.send(b"u")
        assert b.recv(4) == b"u"
        a.sendmsg([b"m"])
        assert b.recv(4) == b"m"
    assert network_stub.violations == []


def test_tcp_send_on_loopback_unaffected(network_stub):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    with srv, socket.create_connection(srv.getsockname(), timeout=2) as cli:
        conn, _ = srv.accept()
        with conn:
            cli.send(b"t")
            cli.sendall(b"u")
            conn.settimeout(2)
            got = b""
            while len(got) < 2:
                got += conn.recv(4)
            assert got == b"tu"
    assert network_stub.violations == []


async def test_asyncio_datagram_loopback_round_trip(network_stub):
    loop = asyncio.get_running_loop()
    got: asyncio.Future[bytes] = loop.create_future()

    class _Rx(asyncio.DatagramProtocol):
        def datagram_received(self, data: bytes, addr: Any) -> None:
            if not got.done():
                got.set_result(data)

    rx_t, _ = await loop.create_datagram_endpoint(_Rx, local_addr=("127.0.0.1", 0))
    tx_t, _ = await loop.create_datagram_endpoint(
        asyncio.DatagramProtocol, remote_addr=rx_t.get_extra_info("sockname")
    )
    try:
        tx_t.sendto(b"hello")
        assert await asyncio.wait_for(got, 2) == b"hello"
    finally:
        tx_t.close()
        rx_t.close()
    assert network_stub.violations == []
