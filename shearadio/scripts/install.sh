#!/usr/bin/env bash
# SHEAradio installer for Linux and macOS. Run from a clone of the repo:  scripts/install.sh
# Creates a private virtualenv (no system Python changes) and links `shearadio` into ~/.local/bin.
# Needs no root: ffmpeg comes from pip if the system has none.
#   scripts/install.sh --uninstall
set -euo pipefail
cd "$(dirname "$0")/.."
VENV="${SHEA_VENV:-$HOME/.local/share/shearadio/venv}"
BIN="$HOME/.local/bin"
say() { printf '\n==> %s\n' "$*"; }

if [ "${1:-}" = "--uninstall" ]; then
  rm -rf "$VENV" "$BIN/shearadio"
  echo "Removed. Settings (~/.config/shearadio) and your station book (~/.local/share/shearadio) were kept."
  exit 0
fi

PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3.9 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then PY="$c"; break; fi
done
[ -n "$PY" ] || { echo "Needs Python 3.9 or newer with venv (Debian/Ubuntu: sudo apt install python3-venv)." >&2; exit 1; }

EXTRA=".[ffmpeg,voice]"
if command -v ffmpeg >/dev/null 2>&1; then EXTRA=".[voice]"; fi

say "Creating $VENV with $($PY --version)"
mkdir -p "$(dirname "$VENV")" "$BIN"
"$PY" -m venv "$VENV"
"$VENV/bin/python" -m pip install --quiet --upgrade pip setuptools wheel
say "Installing SHEAradio ($EXTRA)"
"$VENV/bin/python" -m pip install --upgrade "$EXTRA" || { echo "The DJ voice package did not install here; carrying on without it."; "$VENV/bin/python" -m pip install --upgrade ".[ffmpeg]"; }
ln -sf "$VENV/bin/shearadio" "$BIN/shearadio"

say "Self-test"
"$VENV/bin/shearadio" --selftest | tail -3
say "Doctor"
"$VENV/bin/shearadio" --doctor || echo "(see the FAIL lines above; the radio needs sound output and ffmpeg)"
case ":$PATH:" in
  *":$BIN:"*) printf '\nInstalled. Run:  shearadio\nFor DJ Shea to announce songs:  shearadio voice install\n' ;;
  *) printf '\nInstalled. Add this to your shell profile, then run shearadio:\n  export PATH="$HOME/.local/bin:$PATH"\n' ;;
esac
