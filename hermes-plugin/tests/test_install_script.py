"""Offline checks for the release mode of scripts/install-in-container.sh (fake curl, uv and hermes)."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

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


def _release(root: Path) -> Path:
    release = root / "release"
    release.mkdir()
    plugin = root / "src" / "carlearn"
    plugin.mkdir(parents=True)
    (plugin / "plugin.yaml").write_text("name: carlearn\n", encoding="utf-8")
    with tarfile.open(release / PLUGIN, "w:gz") as archive:
        archive.add(plugin, arcname="carlearn")
    (release / WHEEL).write_bytes(b"wheel")
    (release / "learnontheroad_studio-constraints.txt").write_text("sherpa-onnx==2.0.3\n", encoding="utf-8")
    lines = [f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in sorted(release.iterdir())]
    (release / "SHA256SUMS.txt").write_text("".join(lines), encoding="utf-8")
    return release


def _run(tmp_path: Path, release: Path) -> tuple[subprocess.CompletedProcess[str], str]:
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
        [SH, str(SCRIPT), "--from-release", "latest"], env=env, capture_output=True, text=True, check=False
    )
    return result, log.read_text(encoding="utf-8")


def test_release_install_verifies_and_installs_plugin_and_studio(tmp_path: Path) -> None:
    result, log = _run(tmp_path, _release(tmp_path))

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "home" / "plugins" / "carlearn" / "plugin.yaml").is_file()
    assert "releases/download/v1.2.3/" + PLUGIN in log
    install = next(line for line in log.splitlines() if line.startswith("uv tool install"))
    assert install.endswith(WHEEL)
    assert "learnontheroad_studio-constraints.txt" in install
    assert "hermes plugins enable carlearn" in log


def test_release_install_rejects_tampered_wheel(tmp_path: Path) -> None:
    release = _release(tmp_path)
    (release / WHEEL).write_bytes(b"tampered")

    result, log = _run(tmp_path, release)

    assert result.returncode != 0
    assert "Checksum mismatch" in result.stderr
    assert "uv tool install" not in log
    assert not (tmp_path / "home" / "plugins" / "carlearn").exists()
