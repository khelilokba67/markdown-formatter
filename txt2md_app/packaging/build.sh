#!/usr/bin/env bash
# Builds the window app and the console tool on Linux or macOS.
# Usage: packaging/build.sh            folder builds
#        packaging/build.sh onefile    single-file builds
set -euo pipefail                                   # stop at the first error
cd "$(dirname "$0")/.."                             # project folder
PY="${PYTHON:-python3}"                             # interpreter (override with PYTHON=...)
export TXT2MD_ONEFILE=$([ "${1:-}" = "onefile" ] && echo 1 || echo 0)   # single file or folder
"$PY" -m pip install --disable-pip-version-check -r requirements-dev.txt
TXT2MD_TARGET=gui "$PY" -m PyInstaller --noconfirm --clean --workpath build/gui --distpath dist packaging/txt2md.spec
TXT2MD_TARGET=cli "$PY" -m PyInstaller --noconfirm --clean --workpath build/cli --distpath dist packaging/txt2md.spec
echo "Done: dist/txt2md/ (window) and dist/txt2md-cli/ (console)"
