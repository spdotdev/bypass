# Using Your EQ Export with EasyEffects (Linux)

## What You Need

- **EasyEffects** — system-wide audio effects for PipeWire on Linux
  Install via your package manager or Flatpak.

## Installation

**Flatpak (recommended):**
```bash
flatpak install flathub com.github.wwmm.easyeffects
```

**Ubuntu/Debian:**
```bash
sudo apt install easyeffects
```

**Arch Linux:**
```bash
sudo pacman -S easyeffects
```

> EasyEffects requires **PipeWire**. It does not work with PulseAudio alone.
> Check with: `pactl info | grep "Server Name"`

## Loading the Exported Preset

1. Click **Export → EasyEffects (.json)** in BYPASS.
2. Save the file to `~/.config/easyeffects/output/` with a `.json` extension
   (e.g. `~/.config/easyeffects/output/bypass_footstep.json`).
3. Open EasyEffects.
4. In the **Output** tab, click the preset dropdown at the top.
5. Your preset will appear in the list — click it to apply.

## Verifying It Works

- Use the **bypass** toggle in EasyEffects to compare raw vs. EQ audio.
- The footstep-focused curve will sound noticeably thin and bright — that is correct.

## Tips

- **Auto-load:** In EasyEffects Preferences → General, enable **Start Service at Login** to have your EQ active from boot.
- **Per-app routing:** PipeWire allows routing individual apps through EasyEffects independently. Use the **Applications** tab to control this.
- **Latency:** EasyEffects adds a small processing delay (~5–10 ms). This is imperceptible in gaming.

## Troubleshooting

| Problem | Fix |
|---|---|
| Preset not showing | Make sure the JSON file is in the correct directory and has a `.json` extension. |
| No effect | Ensure PipeWire is running: `systemctl --user status pipewire` |
| Crackling audio | Increase buffer size in EasyEffects Preferences → PipeWire settings. |
| EasyEffects won't start | Check that `wireplumber` or `pipewire-media-session` is running. |
