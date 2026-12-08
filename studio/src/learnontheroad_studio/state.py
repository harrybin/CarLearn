"""Private persistent Studio identity and local state directory."""

import os
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from learnontheroad_studio.packaging import load_or_create_signing_key, protect_private_file


def state_directory() -> Path:
    # Keep existing identities and caches across the product rename.
    override = os.environ.get("CARLEARN_STUDIO_HOME")
    root = Path(override) if override else Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local/share")))
    result = root if override else root / "carlearn"
    result.mkdir(parents=True, exist_ok=True, mode=0o700)
    return result


def signing_key(root: Path) -> Ed25519PrivateKey:
    return load_or_create_signing_key(root / "signing.key")


def write_secret(path: Path, data: bytes) -> None:
    with path.open("wb") as stream:
        protect_private_file(path)
        stream.write(data)
