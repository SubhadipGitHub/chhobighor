#!/bin/bash
# Makes the Mac app: dist/Chhobighor, one file that runs without Python installed.
# Double-click it on a Mac. Needs internet once (PyInstaller goes into build/venv).
# A build runs on the kind of Mac it was made on: Apple Silicon (M1 and later) or Intel.
cd "$(dirname "$0")" || exit 1
pause() { if [ -t 0 ]; then read -n 1 -s -r -p "Press any key to close"; echo; fi; }
fail() { echo; echo "Build failed. The app still runs with start_mac.command."; pause; exit 1; }

# Python 3.10 or newer (macOS's own python3 can be 3.9, too old)
PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.10 or newer is needed to build. Install it from https://www.python.org/downloads/ and try again."
  fail
fi
echo "Building with $("$PY" --version) on $(uname -m)..."

echo "Installing PyInstaller into build/venv (needs internet once)..."
"$PY" -m venv build/venv || fail
build/venv/bin/python -m pip install --quiet --upgrade pip pyinstaller || fail
build/venv/bin/python -m PyInstaller --noconfirm --onefile --name Chhobighor --add-data "web:web" chhobighor.py || fail
if [ -f config.json ]; then cp config.json dist/config.json; fi

echo
echo "Done: dist/Chhobighor  (keep config.json next to it)"
pause
