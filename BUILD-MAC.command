#!/bin/bash
# Builds Apex for the kind of Mac it runs on, Apple silicon or Intel. BUILD.bat does the same on Windows.
# It works with the old bash of macOS (3.2).
HERE="$(cd "$(dirname "$0")" && pwd)" || exit 1
CACHE="$HOME/Library/Caches/VijethaArc/ApexBuild"          # not beside this file: a folder that iCloud looks after can spoil the seal of the program
VENV="$CACHE/venv-$(uname -m)"
PSK="import ssl; assert hasattr(ssl.SSLContext, 'set_psk_client_callback')"

stop() {
  echo
  printf '%s\n' "$@"
  echo
  read -r -p "Press Return to close. "
  exit 1
}
fail() {
  stop "*** BUILD FAILED - scroll up to see the error, and send me a photo or a copy of it. ***" "$@"
}

echo "=============================================================="
echo "  Apex - build the program for this Mac"
echo "  Result (next to this file): Apex-<version>-Mac-<kind>.dmg"
echo "=============================================================="
echo

[ "$(uname)" = Darwin ] || stop "This file is for a Mac. On Windows, double-click BUILD.bat."
for f in app/apex_window.py app/requirements-mac.txt app/tools/build_mac.py app/tools/have_libraries.py app/README-MAC.txt; do
  [ -f "$HERE/$f" ] || stop "Missing file: $f" "This folder is incomplete. Unzip the full source zip again and run this file from it."
done

# what an earlier window left behind does not reach the build
unset APEX_EDITION UNT_EDITION

# Only the Python of python.org: the program it makes also runs on an older macOS than the one of this Mac
PY=""
for v in 3.13 3.14; do
  p="/Library/Frameworks/Python.framework/Versions/$v/bin/python$v"
  [ -z "$PY" ] && [ -x "$p" ] && "$p" -c "$PSK" 2>/dev/null && PY="$p"
done
[ -n "$PY" ] || stop "Python 3.13 from python.org was not found on this Mac. The one of Homebrew or of Apple is not enough." \
  " 1. Open https://www.python.org/downloads/macos/ and download the macOS installer of Python 3.13." \
  " 2. Open it and press Continue until it is installed." \
  " 3. Run this file again."

# PyInstaller uses two of Apple's tools, which are not on every Mac
if ! xcode-select -p >/dev/null 2>&1; then
  xcode-select --install >/dev/null 2>&1
  stop "Apple's Command Line Tools are needed, and the Mac now offers to install them. Press Install." "When that is finished, run this file again."
fi
# An Xcode that is damaged or half updated has them, but they do not run. Apple's smaller set of tools is enough, and is used for this build only
if ! lipo -info /bin/ls >/dev/null 2>&1; then
  export DEVELOPER_DIR="/Library/Developer/CommandLineTools"
  if ! lipo -info /bin/ls >/dev/null 2>&1; then
    xcode-select --install >/dev/null 2>&1
    stop "Apple's developer tools on this Mac do not work. This is often an Xcode that is not fully updated." \
      " 1. If the Mac offers to install the Command Line Tools, press Install and wait until that is finished." \
      " 2. If it offers nothing, open Xcode once and accept what it wants to install, or update it in the App Store." \
      " 3. Run this file again."
  fi
  echo "Xcode on this Mac does not work, so the Command Line Tools are used for this build."
fi
echo "Using: $("$PY" --version)"

# The libraries are kept for the next version too, so only the first run is slow
if ! "$VENV/bin/python" -c "$PSK; import pip" 2>/dev/null; then
  echo "Creating the build environment..."
  rm -rf "$VENV"
  "$PY" -m venv "$VENV" || fail
fi
if ! "$VENV/bin/python" "$HERE/app/tools/have_libraries.py" "$HERE/app/requirements-mac.txt"; then
  echo "Installing libraries - needs internet the first time..."
  "$VENV/bin/python" -m pip install --disable-pip-version-check -q -r "$HERE/app/requirements-mac.txt" || fail "Check the internet connection, then run this file again."
fi

echo
echo "Building Apex and testing it - takes 2-5 minutes..."
"$VENV/bin/python" "$HERE/app/tools/build_mac.py" --work "$CACHE/work" || fail
made="$(ls -t "$CACHE"/work/Apex-*.dmg | head -n 1)"      # the newest, when an earlier build left one
[ -n "$made" ] || fail
mv -f "$made" "$HERE/" || fail
rm -rf "$CACHE/work"

echo
echo "=============================================================="
echo "  DONE:  $HERE/$(basename "$made")"
echo "  Open it and drag Apex to Applications. Its READ ME FIRST has the rest."
echo "=============================================================="
open -R "$HERE/$(basename "$made")"
