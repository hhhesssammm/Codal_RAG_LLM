from contextvars import ContextVar
from functools import wraps
from pathlib import Path
import os
import socket
import pytest

from codal_rag.config import load_config
from codal_rag.chunking.tokenization import WhitespaceTokenizer


# Only an ephemeral listener created inside the standard library's socketpair
# may receive a connection. No call-stack names or process-wide unlock window.
_pair_target = ContextVar("offline_pair_target", default=None)


def _inside_socketpair(factory):
    @wraps(factory)
    def pair(*args, **kwargs):
        token = _pair_target.set(())
        try:
            return factory(*args, **kwargs)
        finally:
            _pair_target.reset(token)

    return pair


def clear_runtime_environment(monkeypatch):
    # Isolate all scalar overrides, including future settings and UI paths.
    for key in tuple(os.environ):
        if key.upper().startswith(("CODAL_", "OPENAI_")):
            monkeypatch.delenv(key, raising=False)


@pytest.fixture(autouse=True)
def no_network(request, monkeypatch):
    if request.node.get_closest_marker("external"):
        return

    bind = socket.socket.bind

    def track_pair_bind(sock, address):
        result = bind(sock, address)
        if (
            _pair_target.get() == ()
            and sock.type == socket.SOCK_STREAM
            and sock.family in (socket.AF_INET, socket.AF_INET6)
            and address[0] in ("127.0.0.1", "::1")
            and address[1] == 0
        ):
            _pair_target.set((sock.family, sock.getsockname()[:2]))
        return result

    def blocked(*args, **kwargs):
        raise AssertionError("Default tests must not access external services")

    def restrict(connect):
        def guarded(sock, address):
            if (
                isinstance(address, tuple)
                and sock.type == socket.SOCK_STREAM
                and _pair_target.get() == (sock.family, address[:2])
            ):
                _pair_target.set(None)  # one connection, including nonblocking connect
                return connect(sock, address)
            return blocked()

        return guarded

    monkeypatch.setattr(socket, "socketpair", _inside_socketpair(socket.socketpair))
    monkeypatch.setattr(socket.socket, "bind", track_pair_bind)
    for name in ("connect", "connect_ex"):
        monkeypatch.setattr(socket.socket, name, restrict(getattr(socket.socket, name)))
    monkeypatch.setattr(socket, "create_connection", blocked)
    for name in ("sendto", "sendmsg"):
        if hasattr(socket.socket, name):
            monkeypatch.setattr(socket.socket, name, blocked)
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setenv("TRANSFORMERS_OFFLINE", "1")
    clear_runtime_environment(monkeypatch)
    return _inside_socketpair


@pytest.fixture
def tokenizer():
    return WhitespaceTokenizer()


@pytest.fixture
def smoke_config(tmp_path):
    return load_config(environ={}, overrides={
        'project_root': tmp_path, 'top_k': 3,
        'chunking': {'max_tokens': 45, 'baseline_overlap': 10},
        'embedding': {'backend': 'hash', 'model': 'smoke-hash-v1', 'tokenizer': 'whitespace',
                      'query_prefix': '', 'passage_prefix': ''}})


@pytest.fixture
def markdown():
    return (Path(__file__).parent / 'fixtures' / 'report.md').read_text(encoding='utf-8')


@pytest.fixture
def corpus(tmp_path, markdown):
    directory = tmp_path / 'documents'
    for company in ('alpha', 'beta'):
        path = directory / company / 'report.md'
        path.parent.mkdir(parents=True)
        path.write_text(markdown, encoding='utf-8')
    return directory
