#!/bin/sh
# Installs the CarLearn Hermes plugin and its Studio sidecar *inside* a running Hermes container.
#
#   docker cp hermes-plugin <container>:/opt/data/carlearn-src/hermes-plugin
#   docker cp studio        <container>:/opt/data/carlearn-src/studio
#   docker exec -u root <container> chown -R hermes:hermes /opt/data/carlearn-src
#   docker exec -u hermes <container> sh /opt/data/carlearn-src/hermes-plugin/scripts/install-in-container.sh
#
# Idempotent: re-run it after copying a newer checkout. Everything lands on the /opt/data volume,
# so it survives image updates. No secret is read or written here.
set -eu

UV_VERSION="${UV_VERSION:-0.13.13}"
SRC="${CARLEARN_SRC:-/opt/data/carlearn-src}"
HOME_DIR="${HOME:-/opt/data}"
BIN="$HOME_DIR/.local/bin"
PLUGINS="${HERMES_HOME:-/opt/data}/plugins"

say() { printf '\n== %s\n' "$*"; }

[ "$(id -u)" != "0" ] || { echo "Bitte als Benutzer 'hermes' ausführen (docker exec -u hermes …)." >&2; exit 1; }
[ -d "$SRC/hermes-plugin/carlearn" ] || { echo "Plugin-Quelle fehlt: $SRC/hermes-plugin/carlearn" >&2; exit 1; }
[ -f "$SRC/studio/pyproject.toml" ] || { echo "Studio-Quelle fehlt: $SRC/studio" >&2; exit 1; }

case "$(uname -m)" in
  aarch64|arm64) UV_TARGET=aarch64-unknown-linux-gnu ;;
  x86_64|amd64) UV_TARGET=x86_64-unknown-linux-gnu ;;
  *) echo "Nicht unterstützte Architektur: $(uname -m)" >&2; exit 1 ;;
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

say "CarLearn Studio (Python 3.12, gesperrte Versionen aus uv.lock)"
constraints="$(mktemp)"
(cd "$SRC/studio" && "$UV" export --frozen --no-dev --no-hashes --no-emit-project -q -o "$constraints")
grep -q '^sherpa-onnx==1.12.40' "$constraints" || { echo "sherpa-onnx muss 1.12.40 sein (Piper-Frontend)." >&2; exit 1; }
"$UV" tool install --force --python 3.12 --managed-python -c "$constraints" "$SRC/studio"
rm -f "$constraints"
STUDIO_PY="$HOME_DIR/.local/share/uv/tools/carlearn-studio/bin/python"
"$STUDIO_PY" -c "import carlearn_studio.pipeline, sherpa_onnx, lameenc; print('studio ok, sherpa-onnx', sherpa_onnx.__version__)"

say "Copilot-Runtime vorladen (GitHub-Release, SHA-256-geprüft, nach $HOME_DIR/.cache)"
"$STUDIO_PY" -m copilot download-runtime

say "Plugin nach $PLUGINS/carlearn"
mkdir -p "$PLUGINS"
rm -rf "$PLUGINS/carlearn.new"
cp -R "$SRC/hermes-plugin/carlearn" "$PLUGINS/carlearn.new"
find "$PLUGINS/carlearn.new" -name __pycache__ -type d -prune -exec rm -rf {} +
rm -rf "$PLUGINS/carlearn"
mv "$PLUGINS/carlearn.new" "$PLUGINS/carlearn"

say "Plugin aktivieren"
hermes plugins enable carlearn
if [ "$(hermes config get plugins.isolation 2>/dev/null | tail -n1)" = "host" ]; then
  echo "WARNUNG: plugins.isolation=host puffert Dashboard-Antworten (60 s). Für Downloads: hermes config set plugins.isolation in_process" >&2
fi

say "Fertig. Jetzt Copilot-Token setzen (docs/hermes.md, Schritt 4) und den Container neu starten."
