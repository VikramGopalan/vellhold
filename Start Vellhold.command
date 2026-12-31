#!/bin/bash
# opens Vellhold. It runs only on this Mac, as long as this window is open
cd "$(dirname "$0")" || exit 1
for p in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3; do
  q="$(command -v "$p")" || continue
  # the python3 that comes with macOS is only a placeholder until Apple's developer tools are there
  [ "$q" = /usr/bin/python3 ] && [ "$(uname)" = Darwin ] && ! xcode-select -p >/dev/null 2>&1 && continue
  "$q" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null && exec "$q" app/server.py
done
echo "Vellhold needs Python 3.9 or newer. It is free."
echo "Download it from https://www.python.org/downloads/ and install it, then double-click this file again."
open "https://www.python.org/downloads/macos/" 2>/dev/null
read -r -p "Press Enter to close. "
