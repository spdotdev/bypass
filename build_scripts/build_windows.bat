@echo off
REM BYPASS — Windows PyInstaller build
REM Run from the \ directory.

echo Building BYPASS for Windows...

call .venv\Scripts\activate.bat

pyinstaller ^
  --name "BYPASS" ^
  --onefile ^
  --windowed ^
  --add-data "assets;assets" ^
  --hidden-import "PySide6.QtSvg" ^
  --hidden-import "sounddevice" ^
  main.py

echo.
echo Build complete. Executable: dist\BYPASS.exe
