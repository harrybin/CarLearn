import socket

import pytest


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch: pytest.MonkeyPatch) -> None:
    original = socket.socket.connect
    original_ex = socket.socket.connect_ex

    def blocked(connection: socket.socket, address: object) -> None:
        if isinstance(address, tuple) and address[0] in {"127.0.0.1", "::1"}:
            original(connection, address)
            return
        raise AssertionError(f"Tests must use recorded fixtures, not connect to {address}")

    def blocked_ex(connection: socket.socket, address: object) -> int:
        if isinstance(address, tuple) and address[0] in {"127.0.0.1", "::1"}:
            return original_ex(connection, address)
        raise AssertionError(f"Tests must use recorded fixtures, not connect to {address}")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked_ex)
