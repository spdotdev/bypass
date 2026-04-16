#!/usr/bin/env bash
# BYPASS — Linux/macOS Installation Script
# Run: bash scripts/install.sh

set -euo pipefail

echo -e "\033[36mBYPASS Installer (Linux/macOS)\033[0m"
echo -e "\033[36m================================\033[0m"

# Check Python 3.10+
if ! command -v python3 &>/dev/null; then
    echo "Error: python3 is required." >&2
    exit 1
fi

PY_VER=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "Found: Python $PY_VER"

# Check ffmpeg
if ! command -v ffmpeg &>/dev/null; then
    echo -e "\033[33mWARNING: ffmpeg not found. Video import will not work.\033[0m"
    echo "  Ubuntu/Debian: sudo apt install ffmpeg"
    echo "  Arch:          sudo pacman -S ffmpeg"
    echo "  macOS:         brew install ffmpeg"
fi

# Create and activate venv
echo "Creating virtual environment..."
python3 -m venv .venv
source .venv/bin/activate

# Upgrade pip
pip install --upgrade pip --quiet

# Install dependencies
echo "Installing dependencies..."
pip install -r requirements.txt

echo ""
echo -e "\033[32mInstallation complete.\033[0m"
echo -e "\033[36mActivate venv: source .venv/bin/activate\033[0m"
echo -e "\033[36mRun the app:   python main.py\033[0m"
