# BYPASS — Windows Installation Script
# Run in PowerShell: .\scripts\install.ps1

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Write-Host "BYPASS Installer (Windows)" -ForegroundColor Cyan
Write-Host "================================" -ForegroundColor Cyan

# Check Python
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Write-Error "Python 3.10+ is required. Download from https://python.org"
    exit 1
}

$version = python --version 2>&1
Write-Host "Found: $version" -ForegroundColor Green

# Create and activate venv
Write-Host "Creating virtual environment..." -ForegroundColor Yellow
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Upgrade pip silently
python -m pip install --upgrade pip --quiet

# Install dependencies
Write-Host "Installing dependencies..." -ForegroundColor Yellow
pip install -r requirements.txt

Write-Host ""
Write-Host "Installation complete." -ForegroundColor Green
Write-Host "Run the app with:  python main.py" -ForegroundColor Cyan
Write-Host ""
Write-Host "NOTE: ffmpeg must be installed separately and on PATH for video import." -ForegroundColor Yellow
Write-Host "Download: https://ffmpeg.org/download.html" -ForegroundColor Yellow
