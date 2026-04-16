# PLAN

Here is the comprehensive, highly detailed project specification document designed specifically to be fed into Anthropic Claude Code. It acts as a complete blueprint, defining the architecture, dependencies, state management, and implementation phases so the AI assistant can build the application systematically.

Copy and paste everything below the line directly into your Claude Code session.

---

# Project Specification: Tactical FPS Audio Analyzer & EQ Generator

## Project Overview
A cross-platform (Windows/Linux) desktop application written in Python. It extracts audio from gameplay videos, analyzes frequencies to isolate specific sounds (like footsteps), provides a real-time visual spectrum analyzer, allows manual Parametric EQ tweaking, and exports the final curve to system-wide EQ managers (Equalizer APO for Windows, EasyEffects for Linux).

## Tech Stack & Dependencies
The project uses Python 3.10+ with the following primary libraries. 

* **PySide6:** GUI framework.
* **PyQtGraph:** Real-time 60fps spectrum analysis drawing.
* **librosa:** Audio file loading, transient detection, and FFT analysis.
* **scipy:** Digital Signal Processing (DSP), generating bandpass/peak filters.
* **pydub:** Audio playback, looping, and applying real-time filters.
* **ffmpeg-python:** Extracting audio streams from video files (mp4, mkv).
* **numpy:** Fast array manipulation for audio chunks.
* **PyInstaller:** Packaging the application into standalone binaries.

## Directory Architecture
Create the following modular project structure:

```text
fps_audio_analyzer/
├── main.py
├── requirements.txt
├── core/
│   ├── __init__.py
│   ├── audio_extractor.py
│   ├── analyzer.py
│   ├── dsp_engine.py
│   └── exporter.py
├── ui/
│   ├── __init__.py
│   ├── main_window.py
│   ├── spectrum_graph.py
│   ├── eq_controls.py
│   └── manual_viewer.py
├── assets/
│   ├── presets.json
│   ├── manuals/
│   │   ├── win_apo.md
│   │   └── lin_easyeffects.md
├── scripts/
│   ├── install.ps1
│   └── install.sh
└── build_scripts/
    ├── build_windows.bat
    └── build_linux.sh
```

## Module Specifications

### 1. UI & State Management (`ui/main_window.py`)
This is the central hub. It maintains the global state of the application.
* **State Variables:** Current media file path, current EQ nodes (Frequency, Gain, Q-Factor), playback status, loop start/end timestamps, bypass toggle boolean.
* **Layout:** * Top Bar: Media import button, Auto-Analyze buttons (Preloaded vs. Clean Sample).
    * Center: `PyQtGraph` canvas (Spectrum Analyzer).
    * Bottom: Timeline slider, playback controls, A/B Bypass toggle.
    * Right Panel: Dynamic list of EQ parameter sliders, Export buttons.

### 2. Audio Extraction & Playback (`core/audio_extractor.py` & `dsp_engine.py`)
* **Extraction:** Use `ffmpeg-python` to strip audio from imported video and save a temporary `mono_temp.wav` to the system's temp folder.
* **Playback Loop:** Use `pydub` to handle audio playback in a background thread to prevent UI freezing. Implement a 3-5 second timeline loop function.
* **Real-time DSP:** Apply the user's active Parametric EQ nodes to the audio chunk before sending it to the speakers. If Bypass is TRUE, send raw audio.

### 3. Analysis Engine (`core/analyzer.py`)
* **Preloaded Profiles:** Read `assets/presets.json` and update the UI state with predefined EQ nodes.
* **Clean Sample FFT:** Accept a `.wav` file. Run `numpy.fft.rfft` on the sample. Identify the three highest amplitude peaks in the frequency domain. Generate corresponding EQ nodes (Peak filters) centered on those frequencies with a default +6dB gain and Q-factor of 1.4.

### 4. Real-Time Visualizer (`ui/spectrum_graph.py`)
* **Canvas:** Initialize a `PyQtGraph.PlotWidget`.
* **Axes:** Set the X-axis to a logarithmic scale from 20 to 20000 (Hz). Set the Y-axis from -60 to 0 (dB).
* **Drawing Loop:** Hook into the playback audio thread. Receive 2048-sample chunks, calculate FFT, and draw two overlapping curves: Grey (Raw Audio) and Blue (Filtered Audio). Update at 30-60 FPS.

### 5. Export Engine (`core/exporter.py`)
Accepts the current list of EQ nodes from the state manager.
* **Windows (APO):** Format nodes as strings (e.g., `Filter 1: ON PK Fc {hz} Hz Gain {gain} dB Q {q}`) and write to a `.txt` file.
* **Linux (EasyEffects):** Map the nodes into a Python dictionary matching the EasyEffects JSON schema. Use `json.dump()` to write the `.json` file.

### 6. Documentation Viewer (`ui/manual_viewer.py`)
A simple read-only text or markdown viewer widget within a "Help" tab that reads and displays the contents of `assets/manuals/win_apo.md` and `assets/manuals/lin_easyeffects.md`.

## Implementation Phases for Claude

**Phase 1: Project Scaffolding & Core Logic**
Create the directory structure. Implement `requirements.txt`. Build the audio extraction script using `ffmpeg` and the basic audio analysis script to find FFT peaks.

**Phase 2: The DSP & Playback Engine**
Implement the background audio playback thread. Create the DSP logic that applies Parametric EQ (Peak, Highpass, Lowpass) to audio chunks in real-time.

**Phase 3: The GUI & Visualizer**
Build the `PySide6` main window layout. Integrate the `PyQtGraph` canvas and connect it to the audio thread to visualize the FFT spectrum in real-time. Connect the EQ sliders to the DSP engine.

**Phase 4: Export & Polish**
Implement the text and JSON generation for the export engine. Add the documentation viewer tab. Create the one-line installation scripts (`install.ps1`, `install.sh`) and PyInstaller build commands.