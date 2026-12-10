"""Offline checks for the release mode of scripts/install-in-container.sh (fake curl, uv and hermes)."""

from __future__ import annotations

import hashlib
import importlib.util
import os
import shutil
import subprocess
import tarfile
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "install-in-container.sh"
SH = shutil.which("sh")
WHEEL = "learnontheroad_studio-0.1.0-py3-none-any.whl"
PLUGIN = "learnontheroad-hermes-plugin-1.2.3.tar.gz"

pytestmark = pytest.mark.skipif(SH is None or os.name == "nt", reason="POSIX sh required")

FAKE_CURL = """#!/bin/sh
out=""; url=""; head=0
while [ $# -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift ;;
    -w|--proto) shift ;;
    -fsSLI) head=1 ;;
    -*) ;;
    *) url="$1" ;;
  esac
  shift
done
echo "$url" >> "$FAKE_LOG"
if [ "$head" = 1 ]; then printf '%s' "${url%/latest}/tag/v1.2.3"; exit 0; fi
case "$url" in */releases/download/v1.2.3/*) ;; *) exit 22 ;; esac
src="$FAKE_RELEASE/${url##*/}"
[ -f "$src" ] || exit 22
cp "$src" "$out"
"""

FAKE_UV = """#!/bin/sh
if [ "$1" = "--version" ]; then echo "uv fake"; exit 0; fi
echo "uv $*" >> "$FAKE_LOG"
py="$HOME/.local/share/uv/tools/learnontheroad-studio/bin/python"
mkdir -p "$(dirname "$py")"
printf '#!/bin/sh\\necho "python $*" >> "$FAKE_LOG"\\n' > "$py"
chmod +x "$py"
"""

FAKE_HERMES = """#!/bin/sh
echo "hermes $*" >> "$FAKE_LOG"
"""


def _executable(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    path.chmod(0o755)


def _collector() -> ModuleType:
    path = Path(__file__).resolve().parents[2] / "tools" / "release" / "collect_artifacts.py"
    spec = importlib.util.spec_from_file_location("collect_artifacts", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _release(root: Path) -> Path:
    """Public release assets as produced by tools/release/collect_artifacts.py from a minimal collected set."""
    collected = root / "collected"
    plugin = root / "src" / "carlearn"
    plugin.mkdir(parents=True)
    (plugin / "plugin.yaml").write_text("name: carlearn\n", encoding="utf-8")
    collected.mkdir()
    with tarfile.open(collected / "learnontheroad-hermes-plugin.tar.gz", "w:gz") as archive:
        archive.add(plugin, arcname="carlearn")
    shutil.copyfile(SCRIPT, collected / "learnontheroad-hermes-install.sh")
    (collected / WHEEL).write_bytes(b"wheel")
    (collected / "learnontheroad_studio-constraints.txt").write_text("sherpa-onnx==2.0.3\n", encoding="utf-8")
    (collected / "LearnOnTheRoad-1.2.3.apk").write_bytes(b"apk")
    for arch in ("x64", "arm64"):
        (collected / f"LearnOnTheRoad-Studio-Setup-1.2.3-windows-{arch}.exe").write_bytes(b"setup")
    collector = _collector()
    for name in collector.desktop_updates("1.2.3"):
        (collected / name).write_bytes(b"update")
    release = root / "release"
    assert PLUGIN in collector.select_public(collected, release, "1.2.3")
    return release


def _run(
    tmp_path: Path, release: Path, command: list[str] | None = None
) -> tuple[subprocess.CompletedProcess[str], str]:
    home = tmp_path / "home"
    bin_dir = tmp_path / "bin"
    log = tmp_path / "log.txt"
    log.touch()
    _executable(bin_dir / "curl", FAKE_CURL)
    _executable(bin_dir / "hermes", FAKE_HERMES)
    _executable(home / ".local" / "bin" / "uv", FAKE_UV)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "HOME": str(home),
        "HERMES_HOME": str(home),
        "UV_VERSION": "fake",
        "FAKE_LOG": str(log),
        "FAKE_RELEASE": str(release),
    }
    assert SH is not None
    result = subprocess.run(
        [SH, *(command or [str(SCRIPT), "--from-release", "latest"])],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    return result, log.read_text(encoding="utf-8")


def _assert_installed(tmp_path: Path, result: subprocess.CompletedProcess[str], log: str) -> None:
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "home" / "plugins" / "carlearn" / "plugin.yaml").is_file()
    install = next(line for line in log.splitlines() if line.startswith("uv tool install"))
    assert install.endswith(WHEEL)
    assert "learnontheroad_studio-constraints.txt" in install
    assert "hermes plugins enable carlearn" in log


def test_release_install_verifies_and_installs_bundle(tmp_path: Path) -> None:
    result, log = _run(tmp_path, _release(tmp_path))

    _assert_installed(tmp_path, result, log)
    assert "releases/download/v1.2.3/" + PLUGIN in log


def test_documented_one_liner_runs_bundled_installer(tmp_path: Path) -> None:
    release = _release(tmp_path)
    sums = (release / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    for arch in ("x64", "arm64"):
        assert any(line.endswith(f"  LearnOnTheRoad-Studio-Setup-1.2.3-windows-{arch}.exe") for line in sums)
    entry = next(line for line in sums if line.endswith("  " + PLUGIN))
    assert entry.split("  ")[0] == hashlib.sha256((release / PLUGIN).read_bytes()).hexdigest()
    extracted = tmp_path / "extracted"
    with tarfile.open(release / PLUGIN) as bundle:
        bundle.extractall(extracted, filter="data")

    result, log = _run(tmp_path, release, [str(extracted / "install.sh")])

    _assert_installed(tmp_path, result, log)
    assert "releases/download" not in log


def test_release_install_rejects_tampered_bundle(tmp_path: Path) -> None:
    release = _release(tmp_path)
    (release / PLUGIN).write_bytes(b"tampered")

    result, log = _run(tmp_path, release)

    assert result.returncode != 0
    assert "Checksum mismatch" in result.stderr
    assert "uv tool install" not in log
    assert not (tmp_path / "home" / "plugins" / "carlearn").exists()
