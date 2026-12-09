#!/bin/bash
cd "$(dirname "$0")"
# Python 3.10 or newer: macOS's own python3 (from the developer tools) can be 3.9, too old.
PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -n "$PY" ]; then
  "$PY" chhobighor.py
elif command -v python3 >/dev/null 2>&1; then
  echo "This Mac's Python is $(python3 --version 2>&1 | cut -d' ' -f2); Chhobighor needs 3.10 or newer."
  echo "Install it from https://www.python.org/downloads/ and try again."
else
  echo "Python 3 is not installed. Install it from https://www.python.org/downloads/ and try again."
fi
read -n 1 -s -r -p "Press any key to close"
