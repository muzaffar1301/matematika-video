#!/usr/bin/env bash
# Bilimjon Studio — Windows uchun tayyor paket (zip) yig'ish. Linux/macOS'da ishga tushiring:
#   bash paket/yig.sh            ->  dist/BilimjonStudio_<versiya>_Windows.zip
# Ichida: portable Python 3.12 (python-build-standalone), Pillow, imageio-ffmpeg, dastur.
set -euo pipefail
ILDIZ="$(cd "$(dirname "$0")/.." && pwd)"
VER=$(python3 -c "import json;print(json.load(open('$ILDIZ/versiya.json'))['versiya'])")
ISH="$ILDIZ/dist/ish"; P="$ISH/BilimjonStudio"
rm -rf "$ISH"; mkdir -p "$P/ilova" "$ISH/wheels"
PY_URL="https://github.com/indygreg/python-build-standalone/releases/download/20241219/cpython-3.12.8+20241219-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
curl -fL --retry 3 -o "$ISH/py.tgz" "$PY_URL"
tar -xzf "$ISH/py.tgz" -C "$P/ilova"          # -> ilova/python/
python3 -m pip download --quiet --only-binary=:all: --platform win_amd64 --python-version 3.12 \
    --implementation cp -d "$ISH/wheels" pillow imageio-ffmpeg
for w in "$ISH"/wheels/*.whl; do python3 -m zipfile -e "$w" "$P/ilova/python/Lib/site-packages/"; done
cp "$ILDIZ/MatematikaVideo.py" "$P/ilova/"
cp "$ILDIZ"/paket/shablon/* "$P/"
mkdir -p "$ILDIZ/dist"; rm -f "$ILDIZ/dist/BilimjonStudio_${VER}_Windows.zip"
(cd "$ISH" && python3 -m zipfile -c "$ILDIZ/dist/BilimjonStudio_${VER}_Windows.zip" BilimjonStudio)
rm -rf "$ISH"
echo "Tayyor: dist/BilimjonStudio_${VER}_Windows.zip"
