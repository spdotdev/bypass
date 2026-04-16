# Using Your EQ Export with Equalizer APO (Windows)

## What You Need

- **Equalizer APO** — free system-wide parametric EQ for Windows
  Download: https://sourceforge.net/projects/equalizerapo/
- **Peace GUI** (optional) — graphical interface for Equalizer APO
  Download: https://sourceforge.net/projects/peace-equalizer-apo-extension/

## Installation

1. Download and run the Equalizer APO installer.
2. During setup, select the audio device you use for gaming (usually your headset or DAC).
3. Restart your computer.

## Loading the Exported Config

1. Click **Export → Equalizer APO (.txt)** in BYPASS.
2. Save the file somewhere you can find it (e.g. `Desktop\my_eq.txt`).
3. Open the **Equalizer APO Configuration Editor** (Start Menu → Equalizer APO → Configuration Editor).
4. In the editor, click the **+** button → **Include** → browse to your saved `.txt` file.
5. Click **File → Save**. The EQ applies immediately — no restart needed.

## Verifying It Works

- Play audio and click the **power button** on your filter module to toggle it on/off.
- You should hear a clear difference: footstep-focused EQ sounds thin and sharp compared to the flat response.

## Tips

- **Preamp:** BYPASS's export automatically calculates the correct preamp value to prevent clipping. Do not remove the `Preamp:` line from the exported file.
- **Multiple profiles:** You can include multiple `.txt` files and comment them in/out with `#` to switch between game profiles.
- **Mic EQ:** Equalizer APO can also process your microphone. Create separate configs for input/output devices.

## Troubleshooting

| Problem | Fix |
|---|---|
| No effect on audio | Make sure Equalizer APO is installed to the correct output device. Re-run installer and select the right device. |
| Distortion / clipping | Check that the Preamp line is present and negative. |
| App doesn't open | Run Configuration Editor as Administrator. |
