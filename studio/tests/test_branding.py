from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization

from learnontheroad_studio.cli import main
from learnontheroad_studio.state import signing_key, state_directory


def test_cli_help_uses_new_executable_brand(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert "learnontheroad-studio" in help_text
    assert "LearnOnTheRoad Studio" in help_text


def test_rename_reuses_legacy_state_and_signing_identity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("CARLEARN_STUDIO_HOME", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    legacy = tmp_path / "carlearn"
    legacy.mkdir()
    before = signing_key(legacy).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    (legacy / "cached-course").write_bytes(b"existing cache")
    assert state_directory() == legacy
    after = signing_key(state_directory()).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    assert after == before
    assert (state_directory() / "cached-course").read_bytes() == b"existing cache"


def test_legacy_state_override_is_still_honored(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CARLEARN_STUDIO_HOME", str(tmp_path))
    assert state_directory() == tmp_path
