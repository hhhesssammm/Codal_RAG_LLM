"""Exercise both TCP self-pipe implementations, even on Unix with native pairs."""

import asyncio
import socket
from concurrent.futures import ThreadPoolExecutor

import pytest


def _fallback_socketpair(client, address):
    client.connect(address)


@pytest.mark.parametrize(
    "delegated", [False, True], ids=["socketpair", "_fallback_socketpair"]
)
def test_tcp_socketpair_paths(monkeypatch, no_network, delegated):
    # Exercise both caller names, and reject the very same call outside the
    # stdlib factory. Use the fixture's wrapper even if pytest imports the
    # repository under a package-qualified name.
    def socketpair():
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            listener.settimeout(2)
            with socket.socket() as client:
                client.settimeout(2)
                if delegated:
                    _fallback_socketpair(client, listener.getsockname())
                else:
                    client.connect(listener.getsockname())
                peer, _ = listener.accept()
                with peer:
                    peer.settimeout(2)
                    client.sendall(b"x")
                    assert peer.recv(1) == b"x"
                with socket.socket() as second:
                    with pytest.raises(AssertionError, match="external services"):
                        second.connect_ex(listener.getsockname())

    monkeypatch.setattr(socket, "socketpair", no_network(socketpair))
    socket.socketpair()
    with pytest.raises(AssertionError, match="external services"):
        socketpair()


def test_asyncio_loop_constructs_and_closes_cleanly():
    loop = asyncio.new_event_loop()
    try:
        loop.call_soon_threadsafe(loop.stop)
        loop.run_forever()
    finally:
        loop.close()
    assert loop.is_closed()


@pytest.mark.parametrize("operation", ["connect", "connect_ex"])
@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "192.0.2.1"])
def test_no_direct_connections(operation, host):
    family = socket.AF_INET6 if host == "::1" else socket.AF_INET
    with socket.socket(family) as sock:
        with pytest.raises(AssertionError, match="external services"):
            getattr(sock, operation)((host, 9))


def test_pair_exception_is_scoped_to_its_thread_listener_and_lifetime(no_network):
    def attempt(target):
        with socket.socket() as client:
            with pytest.raises(AssertionError, match="external services"):
                client.connect(target)

    @no_network
    def interrupted():
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            target = listener.getsockname()
            attempt(("127.0.0.1", 9))
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(attempt, target).result()
            raise RuntimeError("interrupted")

    with pytest.raises(RuntimeError, match="interrupted"):
        interrupted()
    attempt(("127.0.0.1", 9))


def test_high_level_connection_and_datagrams_stay_offline():
    with pytest.raises(AssertionError, match="external services"):
        socket.create_connection(("example.invalid", 9))
    with socket.socket(type=socket.SOCK_DGRAM) as sender:
        with pytest.raises(AssertionError, match="external services"):
            sender.sendto(b"offline", ("127.0.0.1", 9))
