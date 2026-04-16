# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

BYPASS is a cross-platform desktop application (Python/PySide6) for competitive gaming audio analysis. It imports gameplay video or audio files, runs real-time FFT spectrum analysis, lets you tune a parametric EQ visually, and exports the final curve to Equalizer APO (Windows) or EasyEffects (Linux).

## Commands

```bash
# Windows setup
.\scripts\install.ps1

# Linux/macOS setup
bash scripts/install.sh

# Run
python main.py

# Build standalone binary
build_scripts\build_windows.bat   # → dist/BYPASS.exe
build_scripts\build_linux.sh      # → dist/BYPASS
```

## Architecture

| Module | Role |
|--------|------|
| `core/audio_extractor.py` | `extract_audio()` (ffmpeg for video, librosa for audio) + `AudioPlayer` (sounddevice real-time output) |
| `core/dsp_engine.py` | `DSPEngine` — biquad peak/HP/LP filters via Audio EQ Cookbook, scipy `lfilter` with zi state continuity |
| `core/analyzer.py` | Preset loading from `assets/presets.json`; FFT peak detection → `EQNode` list |
| `core/exporter.py` | Generates Equalizer APO `.txt` and EasyEffects `.json` |
| `ui/main_window.py` | Central hub: owns all state, wires player → DSP → queues → visualiser timer |
| `ui/spectrum_graph.py` | `PyQtGraph.PlotWidget`, log-x FFT curves (grey=raw, cyan=filtered), exponential smoothing |
| `ui/eq_controls.py` | Scrollable dynamic EQ node rows (freq spinbox, gain/Q sliders, type combo) |
| `ui/manual_viewer.py` | Markdown viewer for `assets/manuals/` via `QTextBrowser.setMarkdown()` |

**Audio pipeline:** `AudioPlayer` sounddevice callback → `DSPEngine.process()` → raw + filtered chunks → `queue.Queue` → `QTimer` (16 ms) on GUI thread → `SpectrumGraph.update_curves()`.

**Presets:** `assets/presets.json` — CS2, Valorant, Warzone, Apex Legends, General Footstep. Add new game entries following the same schema (name, description, nodes array with freq/gain/q/type).

**ffmpeg:** Must be on `PATH` separately (not installed by pip). Required only for video file import.

## Key Domain Context

- **Equalizer APO** config format: `Preamp: X dB` + `Filter N: ON PK Fc {hz} Hz Gain {db} dB Q {q}` lines.
- **Preamp is mandatory** when boosting: must be ≤ the negative of the highest gain to prevent clipping.
- Footstep EQ cuts bass (< 250 Hz) and boosts mids/highs (1–8 kHz) to surface transients from the noise floor.
