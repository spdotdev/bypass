#!/usr/bin/env bash
# BYPASS — Linux PyInstaller build
# Run from the / directory.

set -euo pipefail

echo "Building BYPASS for Linux..."

source .venv/bin/activate

pyinstaller \
  --name "BYPASS" \
  --onefile \
  --windowed \
  --add-data "assets:assets" \
  --hidden-import "PySide6.QtSvg" \
  --hidden-import "sounddevice" \
  main.py

echo ""
echo "Build complete. Binary: dist/BYPASS"
