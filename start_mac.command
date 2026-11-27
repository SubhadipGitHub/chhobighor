#!/bin/bash
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1; then
  python3 chhobighor.py
else
  echo "Python 3 is not installed. Install it from https://www.python.org/downloads/ and try again."
fi
read -n 1 -s -r -p "Press any key to close"
