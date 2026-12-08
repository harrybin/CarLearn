import sys
from pathlib import Path

import pytest

from learnontheroad_desktop import credentials
from learnontheroad_desktop.controller import desktop_home, worker_command


def test_renamed_desktop_reuses_legacy_data_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("CARLEARN_DESKTOP_HOME", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert desktop_home() == tmp_path / "CarLearnStudio"
    monkeypatch.setenv("CARLEARN_DESKTOP_HOME", str(tmp_path / "custom"))
    assert desktop_home() == tmp_path / "custom"


def test_renamed_desktop_reads_writes_and_deletes_existing_vault_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    entries = {("CarLearn Studio", "copilot"): "existing-token"}

    class Vault:
        def get_password(self, service: str, account: str) -> str | None:
            return entries.get((service, account))

        def set_password(self, service: str, account: str, password: str) -> None:
            entries[service, account] = password

        def delete_password(self, service: str, account: str) -> None:
            del entries[service, account]

    monkeypatch.setattr(credentials, "vault", Vault)
    assert credentials.read_token() == "existing-token"
    with pytest.raises(ValueError, match="."):
        credentials.save_token("short")
    assert credentials.read_token() == "existing-token"
    credentials.save_token("updated-token")
    assert entries == {("CarLearn Studio", "copilot"): "updated-token"}
    credentials.delete_token()
    assert credentials.read_token() is None


def test_worker_uses_new_module_and_preserves_return_arguments(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert worker_command("--worker", "job.json") == [
        sys.executable,
        "-m",
        "learnontheroad_desktop",
        "--worker",
        "job.json",
    ]
