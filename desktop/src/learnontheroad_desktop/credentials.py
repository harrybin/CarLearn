"""Use the Windows vault explicitly: never select a plaintext fallback backend."""

import sys
from typing import Protocol, cast

from learnontheroad_desktop.i18n import tr

SERVICE = "CarLearn Studio"
ACCOUNT = "copilot"


class CredentialVault(Protocol):
    def get_password(self, service: str, account: str) -> str | None: ...
    def set_password(self, service: str, account: str, password: str) -> None: ...
    def delete_password(self, service: str, account: str) -> None: ...


def vault() -> CredentialVault:
    if sys.platform != "win32":
        raise RuntimeError(tr("token.vault"))
    from keyring.backends.Windows import WinVaultKeyring

    return cast(CredentialVault, WinVaultKeyring())  # type: ignore[no-untyped-call]


def read_token() -> str | None:
    return vault().get_password(SERVICE, ACCOUNT)


def save_token(token: str) -> None:
    if not 10 <= len(token) <= 4096 or any(char.isspace() for char in token):
        raise ValueError(tr("token.invalid"))
    vault().set_password(SERVICE, ACCOUNT, token)


def delete_token() -> None:
    backend = vault()
    if backend.get_password(SERVICE, ACCOUNT) is not None:
        backend.delete_password(SERVICE, ACCOUNT)
