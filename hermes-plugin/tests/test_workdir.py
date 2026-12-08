from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from carlearn.core.builder import SubprocessBuilder
from carlearn.core.service import LearnOnTheRoadService, ServiceError
from carlearn.core.settings import Settings
from carlearn.core.workdir import MARKER, WorkdirError, WorkingDirectory

from .conftest import MS_URL, FakeBuilder

ServiceFactory = Callable[..., LearnOnTheRoadService]


def _nas(tmp_path: Path, *, marker: bool = True) -> Path:
    nas = tmp_path / "nas"
    nas.mkdir()
    if marker:
        (nas / MARKER).write_text("", encoding="utf-8")
    return nas


def _settings(path: Path | str) -> Settings:
    return Settings.from_getter(lambda key, default: str(path) if key == "working_directory" else default)


def _files(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


def _symlinks_supported(tmp_path: Path) -> bool:
    try:
        (tmp_path / "probe-link").symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        return False
    (tmp_path / "probe-link").unlink()
    return True


def test_setting_is_parsed_and_defaults_to_empty() -> None:
    assert Settings().working_directory == ""
    assert _settings("  /mnt/carlearn ").working_directory == "/mnt/carlearn"


def test_default_layout_is_unchanged(make_service: ServiceFactory, tmp_path: Path) -> None:
    service = make_service()
    data = tmp_path / "data"
    assert service.jobs.work_root == data / "jobs" / "work"
    assert service.workdir.studio_home == data / "studio"
    job = service.create_package(MS_URL, "de", origin="chat")
    _record, path = service.package(job.id)
    assert path.parent == data / "packages"


def test_custom_working_directory_holds_large_files_only(make_service: ServiceFactory, tmp_path: Path) -> None:
    nas = _nas(tmp_path)
    seen: list[Path] = []

    class RecordingBuilder(FakeBuilder):
        def build(self, url: str, language: str, out_dir: Path, *args: Any, **kwargs: Any) -> Path:
            seen.append(out_dir)
            return super().build(url, language, out_dir, *args, **kwargs)

    service = make_service(RecordingBuilder(), _settings(nas))
    job = service.create_package(MS_URL, "de", origin="chat")
    assert service.job(job.id).state == "succeeded"
    _record, path = service.package(job.id)
    assert path.parent == nas / "packages"
    assert seen == [nas / "work" / job.id / "out"]
    assert not (nas / "work" / job.id).exists()
    data = tmp_path / "data"
    assert (data / "keys" / "signing-ed25519.pem").is_file()
    assert (data / "jobs" / f"{job.id}.json").is_file()
    assert not (data / "packages").exists()
    assert not any(p.suffix == ".pem" or "keys" in p.parts for p in nas.rglob("*"))
    assert service.info()["storage"]["count"] == 1


@pytest.mark.parametrize("missing_dir", [True, False])
def test_unavailable_directory_rejects_job_without_fallback(
    make_service: ServiceFactory, tmp_path: Path, missing_dir: bool
) -> None:
    builder = FakeBuilder()
    target = tmp_path / "missing" if missing_dir else _nas(tmp_path, marker=False)
    service = make_service(builder, _settings(target))
    with pytest.raises(ServiceError) as err:
        service.create_package(MS_URL, "de", origin="chat")
    assert err.value.code == "workdir_unavailable"
    assert err.value.status == 503
    assert str(target) in err.value.message
    assert builder.calls == []
    assert not target.exists() or _files(target) == set()
    assert not (tmp_path / "data" / "packages").exists()
    with pytest.raises(ServiceError):
        service.packages()
    assert service.info()["storage"]["error"]
    service.housekeeping()


def test_read_only_directory_rejects_job(
    make_service: ServiceFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    nas = _nas(tmp_path)
    original = Path.open

    def read_only(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self.name.startswith(".write-test-"):
            raise PermissionError(13, "Read-only file system")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", read_only)
    service = make_service(settings=_settings(nas))
    with pytest.raises(ServiceError) as err:
        service.create_package(MS_URL, "de", origin="chat")
    assert err.value.code == "workdir_unavailable"
    assert "nicht beschreibbar" in err.value.message
    assert _files(nas) == {MARKER}


def test_read_only_directory_reports_error_for_listing(
    make_service: ServiceFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    nas = _nas(tmp_path)
    original = Path.mkdir

    def read_only(self: Path, *args: Any, **kwargs: Any) -> None:
        if nas in self.parents:
            raise PermissionError(13, "Permission denied")
        original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", read_only)
    service = make_service(settings=_settings(nas))
    with pytest.raises(ServiceError) as err:
        service.packages()
    assert err.value.code == "workdir_unavailable"
    assert "nicht beschreibbar" in service.info()["storage"]["error"]


def test_share_lost_while_queued_fails_job(make_service: ServiceFactory, tmp_path: Path) -> None:
    nas = _nas(tmp_path)

    def spawn_after_unmount(target: Callable[[], None]) -> None:
        (nas / MARKER).unlink()
        target()

    builder = FakeBuilder()
    service = make_service(builder, _settings(nas), spawn=spawn_after_unmount)
    job = service.create_package(MS_URL, "de", origin="chat")
    final = service.job(job.id)
    assert final.state == "failed"
    assert final.error is not None
    assert MARKER in final.error
    assert builder.calls == []


@pytest.mark.parametrize("value", ["relative/dir", "/mnt/../etc"])
def test_invalid_paths_are_rejected(tmp_path: Path, value: str) -> None:
    with pytest.raises(WorkdirError):
        WorkingDirectory.from_setting(tmp_path, value).check()


def test_builder_uses_temp_dir_and_protected_studio_home(make_service: ServiceFactory, tmp_path: Path) -> None:
    if not _symlinks_supported(tmp_path):
        pytest.skip("symlinks not supported on this platform")
    nas = _nas(tmp_path)
    settings = _settings(nas)
    service = LearnOnTheRoadService(tmp_path / "data", settings)
    builder = service._default_builder()
    assert isinstance(builder, SubprocessBuilder)
    home = tmp_path / "data" / "studio-home"
    assert builder.studio_home == home
    assert builder.temp_in_workdir
    for name in ("voices", "drafts"):
        assert (home / name).is_symlink()
        assert (home / name).resolve() == (nas / "studio-cache" / name).resolve()
    # Re-preparing is idempotent; a stale link (old share path) is replaced.
    (home / "voices").unlink()
    (home / "voices").symlink_to(tmp_path, target_is_directory=True)
    service._default_builder()
    assert (home / "voices").resolve() == (nas / "studio-cache" / "voices").resolve()
    env = builder.environment(nas / "work" / "x" / "tmp")
    assert env["TMPDIR"] == str(nas / "work" / "x" / "tmp")
    assert env["CARLEARN_STUDIO_HOME"] == str(home)
    assert "TMPDIR" not in builder.environment() or builder.environment()["TMPDIR"] == os.environ.get("TMPDIR")


def test_real_directory_in_studio_home_is_not_replaced(tmp_path: Path) -> None:
    nas = _nas(tmp_path)
    workdir = WorkingDirectory.from_setting(tmp_path / "data", str(nas))
    (workdir.studio_home / "voices").mkdir(parents=True)
    (workdir.studio_home / "voices" / "keep.onnx").write_text("x", encoding="utf-8")
    with pytest.raises(WorkdirError):
        workdir.prepare_studio_home()
    assert (workdir.studio_home / "voices" / "keep.onnx").is_file()


def test_foreign_content_is_rejected_without_writing(make_service: ServiceFactory, tmp_path: Path) -> None:
    share_root = _nas(tmp_path)
    (share_root / "Filme").mkdir()
    (share_root / "Serien").mkdir()
    builder = FakeBuilder()
    service = make_service(builder, _settings(share_root))
    with pytest.raises(ServiceError) as err:
        service.create_package(MS_URL, "de", origin="chat")
    assert err.value.code == "workdir_unavailable"
    assert err.value.status == 503
    assert "fremde Inhalte" in err.value.message
    assert "Filme, Serien" in err.value.message
    assert builder.calls == []
    assert sorted(p.name for p in share_root.iterdir()) == [MARKER, "Filme", "Serien"]
    assert "fremde Inhalte" in service.info()["storage"]["error"]


def test_own_entries_are_accepted(make_service: ServiceFactory, tmp_path: Path) -> None:
    nas = _nas(tmp_path)
    for name in ("packages", "work", "studio-cache"):
        (nas / name).mkdir()
    service = make_service(settings=_settings(nas))
    job = service.create_package(MS_URL, "de", origin="chat")
    assert service.job(job.id).state == "succeeded"


@pytest.mark.parametrize("name", ["@eaDir", "#recycle", ".DS_Store", "lost+found", "carlearn-data"])
def test_any_other_entry_is_foreign(make_service: ServiceFactory, tmp_path: Path, name: str) -> None:
    nas = _nas(tmp_path)
    (nas / name).mkdir()
    builder = FakeBuilder()
    service = make_service(builder, _settings(nas))
    with pytest.raises(ServiceError) as err:
        service.create_package(MS_URL, "de", origin="chat")
    assert err.value.code == "workdir_unavailable"
    assert f"fremde Inhalte ({name})" in err.value.message
    assert builder.calls == []


def test_foreign_content_appearing_before_build_fails_job(make_service: ServiceFactory, tmp_path: Path) -> None:
    nas = _nas(tmp_path)

    def spawn_after_change(target: Callable[[], None]) -> None:
        (nas / "fremd.txt").write_text("x", encoding="utf-8")
        target()

    builder = FakeBuilder()
    service = make_service(builder, _settings(nas), spawn=spawn_after_change)
    final = service.job(service.create_package(MS_URL, "de", origin="chat").id)
    assert final.state == "failed"
    assert final.error is not None
    assert "fremde Inhalte (fremd.txt)" in final.error
    assert builder.calls == []
