#!/bin/sh
# Installs the LearnOnTheRoad Hermes plugin and its Studio sidecar inside a running Hermes container.
#
# From a GitHub release: the release asset learnontheroad-hermes-plugin-X.Y.Z.tar.gz bundles the plugin (carlearn/),
# the Studio wheel, the locked constraints and this script as install.sh. After verifying the bundle against the
# release's SHA256SUMS.txt and extracting it, run the bundled copy (docs/hermes.md):
#
#   sh install.sh
#
# Any copy of the script can also download, verify and install a release bundle itself:
#
#   sh install-in-container.sh --from-release [latest|vX.Y.Z]
#
# From a source checkout:
#
#   docker cp hermes-plugin <container>:/opt/data/carlearn-src/hermes-plugin
#   docker cp studio        <container>:/opt/data/carlearn-src/studio
#   docker exec -u root <container> chown -R hermes:hermes /opt/data/carlearn-src
#   docker exec -u hermes <container> sh /opt/data/carlearn-src/hermes-plugin/scripts/install-in-container.sh
#
# Idempotent: re-run it for updates. Everything lands on the /opt/data volume,
# so it survives image updates. No secret is read or written here.
set -eu

UV_VERSION="${UV_VERSION:-0.13.13}"
SRC="${CARLEARN_SRC:-/opt/data/carlearn-src}"
HOME_DIR="${HOME:-/opt/data}"
BIN="$HOME_DIR/.local/bin"
PLUGINS="${HERMES_HOME:-/opt/data}/plugins"

REPO="${CARLEARN_RELEASE_REPO:-harrybin/LearnOnTheRoad}"
RELEASE=""
BUNDLE=""
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

say() { printf '\n== %s\n' "$*"; }
die() { echo "$*" >&2; exit 1; }

case "${1:-}" in
  --from-release) RELEASE="${2:-latest}" ;;
  "") ;;
  *) die "Usage: $0 [--from-release latest|vX.Y.Z]" ;;
esac

[ "$(id -u)" != "0" ] || die "Please run as user 'hermes' (docker exec -u hermes ...)."
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

if [ -n "$RELEASE" ]; then
  if [ "$RELEASE" = "latest" ]; then
    RELEASE="$(curl -fsSLI --proto '=https' -o /dev/null -w '%{url_effective}' "https://github.com/$REPO/releases/latest")"
    RELEASE="${RELEASE##*/}"
  fi
  case "$RELEASE" in
    v[0-9]*.[0-9]*.[0-9]*) ;;
    *) die "Not a release tag: $RELEASE" ;;
  esac
  say "Release $RELEASE from $REPO (SHA-256 verified)"
  BASE="https://github.com/$REPO/releases/download/$RELEASE"
  ARCHIVE="learnontheroad-hermes-plugin-${RELEASE#v}.tar.gz"
  curl -fsSL --proto '=https' -o "$WORK/SHA256SUMS.txt" "$BASE/SHA256SUMS.txt"
  curl -fsSL --proto '=https' -o "$WORK/$ARCHIVE" "$BASE/$ARCHIVE"
  line="$(awk -v n="$ARCHIVE" '$2 == n' "$WORK/SHA256SUMS.txt")"
  [ -n "$line" ] || die "$ARCHIVE is not listed in SHA256SUMS.txt of $RELEASE (no release-all release?)"
  (cd "$WORK" && printf '%s\n' "$line" | sha256sum -c -) || die "Checksum mismatch for $ARCHIVE"
  mkdir "$WORK/bundle"
  tar -xzf "$WORK/$ARCHIVE" -C "$WORK/bundle"
  BUNDLE="$WORK/bundle"
elif [ -f "$SCRIPT_DIR/carlearn/plugin.yaml" ]; then
  BUNDLE="$SCRIPT_DIR"
  say "Release bundle in $BUNDLE"
fi

if [ -n "$BUNDLE" ]; then
  WHEEL="$(find "$BUNDLE" -maxdepth 1 -name 'learnontheroad_studio-*-py3-none-any.whl')"
  [ "$(printf '%s\n' "$WHEEL" | grep -c .)" = "1" ] || die "Expected exactly one Studio wheel in the release bundle"
  PLUGIN_SRC="$BUNDLE/carlearn"
  STUDIO_SPEC="$WHEEL"
  CONSTRAINTS="$BUNDLE/learnontheroad_studio-constraints.txt"
  [ -f "$CONSTRAINTS" ] || die "Release bundle lacks learnontheroad_studio-constraints.txt"
else
  PLUGIN_SRC="$SRC/hermes-plugin/carlearn"
  STUDIO_SPEC="$SRC/studio"
  CONSTRAINTS="$WORK/constraints.txt"
  [ -f "$SRC/studio/pyproject.toml" ] || die "Studio source missing: $SRC/studio"
fi
[ -f "$PLUGIN_SRC/plugin.yaml" ] || die "Plugin missing: $PLUGIN_SRC"

case "$(uname -m)" in
  aarch64|arm64) UV_TARGET=aarch64-unknown-linux-gnu ;;
  x86_64|amd64) UV_TARGET=x86_64-unknown-linux-gnu ;;
  *) echo "Unsupported architecture: $(uname -m)" >&2; exit 1 ;;
esac

say "uv $UV_VERSION ($UV_TARGET)"
mkdir -p "$BIN"
if [ ! -x "$BIN/uv" ] || [ "$("$BIN/uv" --version | cut -d' ' -f2)" != "$UV_VERSION" ]; then
  tmp="$(mktemp -d)"
  base="https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-$UV_TARGET.tar.gz"
  curl -fsSL --proto '=https' -o "$tmp/uv.tar.gz" "$base"
  curl -fsSL --proto '=https' -o "$tmp/uv.sha256" "$base.sha256"
  (cd "$tmp" && echo "$(cut -d' ' -f1 uv.sha256)  uv.tar.gz" | sha256sum -c -)
  tar -xzf "$tmp/uv.tar.gz" -C "$tmp"
  install -m 0755 "$tmp/uv-$UV_TARGET/uv" "$tmp/uv-$UV_TARGET/uvx" "$BIN/"
  rm -rf "$tmp"
fi
UV="$BIN/uv"
"$UV" --version

say "LearnOnTheRoad Studio (Python 3.12, locked versions from studio/uv.lock)"
if [ -z "$BUNDLE" ]; then
  (cd "$SRC/studio" && "$UV" export --frozen --no-dev --no-hashes --no-emit-project -q -o "$CONSTRAINTS")
fi
# The Piper frontend depends on the exact sherpa-onnx release Studio was tested with; never resolve it freely.
grep -q '^sherpa-onnx==' "$CONSTRAINTS" || die "Locked constraints lack a sherpa-onnx pin."
"$UV" tool install --force --python 3.12 --managed-python -c "$CONSTRAINTS" "$STUDIO_SPEC"
STUDIO_PY="$HOME_DIR/.local/share/uv/tools/learnontheroad-studio/bin/python"
"$STUDIO_PY" -c "import learnontheroad_studio.pipeline, sherpa_onnx, lameenc; print('studio ok, sherpa-onnx', sherpa_onnx.__version__)"

say "Preloading Copilot runtime (GitHub release, SHA-256 verified, into $HOME_DIR/.cache)"
"$STUDIO_PY" -m copilot download-runtime

say "Plugin to $PLUGINS/carlearn"
mkdir -p "$PLUGINS"
rm -rf "$PLUGINS/carlearn.new"
cp -R "$PLUGIN_SRC" "$PLUGINS/carlearn.new"
find "$PLUGINS/carlearn.new" -name __pycache__ -type d -prune -exec rm -rf {} +
rm -rf "$PLUGINS/carlearn"
mv "$PLUGINS/carlearn.new" "$PLUGINS/carlearn"

say "Enabling plugin"
hermes plugins enable carlearn
if [ "$(hermes config get plugins.isolation 2>/dev/null | tail -n1)" = "host" ]; then
  echo "WARNING: plugins.isolation=host buffers dashboard responses (60 s). For downloads: hermes config set plugins.isolation in_process" >&2
fi

say "Done. Now set the Copilot token (docs/hermes.md, step 4) and restart the container."
