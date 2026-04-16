# BYPASS

Audio optimization for competitive gaming.

BYPASS provides EQ configurations and analysis methods to enhance footstep audio clarity — cutting environmental clutter and boosting the frequencies that matter for tracking enemy movement.

# WHY

Most games have poor audio mixing. Explosions and gunfire are deafening while crucial footsteps are buried. BYPASS fixes this by boosting the frequencies where footsteps live (1-4kHz) while limiting ear-blasting peaks.

## PROBLEM

- Explosions way too loud
- Enemy footsteps impossible to hear
- Ear fatigue after long sessions

## SOLUTION

- Loudness limiter caps explosions
- EQ boosts footstep frequencies
- Quiet sound boost for subtle cues

---

## Requirements

- `winget install ffmpeg`
- **Windows** with [Equalizer APO](https://sourceforge.net/projects/equalizerapo/) installed
- [Peace GUI](https://sourceforge.net/projects/peace-equalizer-apo-extension/) (optional, for a visual interface)
- Audeze Maxwell headset (configs are tuned for planar drivers, but the approach applies broadly)

---

## EQ Configuration

This is an aggressive tactical EQ curve. It sacrifices full-range audio fidelity in exchange for maximum footstep clarity — boosting the mid/high frequencies where footstep transients live and cutting the low-end rumble that masks them.

### Quick Setup (Copy & Paste)

1. Open the **Equalizer APO Configuration Editor**
2. Click on any blank grey area in the main window (do not have an existing module selected)
3. Press **Ctrl+V** after copying the block below

```
Preamp: -10.5 dB
GraphicEQ: 32 -12; 64 -8; 125 -5; 250 -2; 500 4; 1000 7; 2000 10; 4000 8; 8000 6; 16000 3
```

Two modules will appear instantly: a Preamplification module and a Graphic EQ with the curve applied.

> **Why the preamp?** The curve boosts up to +10dB at 2kHz. Without a compensating preamp of at least -10dB, the signal clips and distorts — defeating the purpose entirely. The -10.5dB preamp is not optional.

### Manual Setup

**Step 1 — Add Preamplification**
1. Click the green **+** icon in the Configuration Editor
2. Select **Basic filters > Preamplification**
3. Set the value to **-10.5 dB**

**Step 2 — Add the Graphic EQ**
1. Click **+** again and select **Graphic EQs > 15-band graphic equalizer**
2. Set each band:

| Frequency | Value |
|-----------|-------|
| 32 Hz     | -12   |
| 64 Hz     | -8    |
| 125 Hz    | -5    |
| 250 Hz    | -2    |
| 500 Hz    | +4    |
| 1000 Hz   | +7    |
| 2000 Hz   | +10   |
| 4000 Hz   | +8    |
| 8000 Hz   | +6    |
| 16000 Hz  | +3    |

Leave all other bands at 0.

**Step 3 — Save**

Press **Ctrl+S**. Equalizer APO applies changes immediately. Toggle the EQ on/off with the power button on the module to confirm it is working — with the EQ on, audio will sound thin and sharp. That is expected.

---

## Analyzing Your Game's Audio

Every game engine has a different footstep profile. If you want to tune the EQ for a specific game, you need to find where its footstep frequencies actually sit.

### Footstep Frequency Bands

| Band | Range | Character |
|------|-------|-----------|
| Thud | 100–250 Hz | Low-end boot impact. Boosting adds weight but muddies explosions. |
| Crunch | 2,000–4,000 Hz | Ground texture — gravel, wood, grass. High ear sensitivity here. |
| Click | 5,000–8,000 Hz | Sharp heel snap and initial impact transient. |

### How to Find Frequencies

1. **Isolate the sound** — Go into a private match. Have someone run on different surfaces (wood, metal, dirt) while you record. No shooting, no music.
2. **Import the recording** — Drop the audio file into Audacity or Reaper.
3. **Enable spectrum view** — In Audacity: click the track dropdown and select **Spectrogram**. In Reaper: add the Voxengo SPAN plugin to a track.
4. **Loop and watch** — Highlight 2 seconds of footsteps and loop it. Watch for frequency spikes that appear each time a foot hits the ground.

### Analysis Tools

**Free**
- [Audacity](https://www.audacityteam.org/) — Import audio, switch to Spectrogram view, see frequency heat maps
- [Voxengo SPAN](https://www.voxengo.com/product/span/) — Real-time FFT analyzer (requires a VST host like Reaper or OBS)
- [Reaper](https://www.reaper.fm/) — DAW with unlimited free evaluation, works as a VST host for SPAN

**Premium**
- **FabFilter Pro-Q 3** — EQ plugin with real-time spectrum analysis and peak freeze
- **iZotope RX** — Detailed spectrogram; can isolate and audition individual sounds by selection

---

## Resources

- [The Ultimate Audeze Maxwell EQ Guide (Reddit)](https://www.reddit.com/r/Audeze/comments/1pwdvxw/the_ultimate_audeze_maxwell_eq_guide_from/)
- [Gaming EQ Presets — Dovesonic](https://dovesonic.com/eq-presets)
- [SoundSight](https://dovesonic.com/product/soundsight)

## FAQ

1. What are the best audio settings to hear footsteps in games?
    The best settings boost frequencies between 1-4kHz where footstep sounds occur, while reducing low bass that masks them. BYPASS "Footstep Focus" profile does exactly this. Additionally, enabling the "Boost Quiet Sounds" feature compresses loud explosions while amplifying subtle footsteps. This combination lets you hear enemy movements clearly without being deafened by gunfire.
2. Is BYPASS safe to use with Valorant's Vanguard anti-cheat?
    Yes, 100% safe. BYPASS processes audio at the Windows driver level. It never interacts with game files, game memory, or game processes. This is the same technology that hardware EQ software (like those from Razer, SteelSeries, or Logitech) uses. Vanguard is designed to detect programs that read/write game memory or inject code—BYPASS does neither.
3. Does BYPASS work with Warzone and other Call of Duty games?
    Yes! BYPASS works system-wide, so it enhances audio from any game including all Call of Duty titles (Warzone, MW3, Black Ops 6). The "Footstep Focus" profile is particularly effective in Warzone for hearing enemy footsteps in buildings and compounds. The loudness limiter also helps protect your ears from the game's notoriously loud audio spikes.
4. What is the Sound Radar and how does it work?
    The Sound Radar is a visual overlay that analyzes your game audio in real-time and displays a directional indicator showing where sounds are coming from. It works by detecting the stereo balance of sounds—when audio is louder in your left channel, the radar shows activity to the left. This gives you a visual representation of sound direction, helping you spot enemies even when footsteps are subtle or you're in a noisy environment. The overlay is always-on-top and works with any game.
5. What's the difference between BYPASS and Windows Loudness Equalization?
    Windows Loudness Equalization is a basic compressor with fixed settings that often introduces noticeable audio artifacts and lag. BYPASS offers: (1) Gaming-optimized compression with fast attack/release times that preserve audio punch; (2) Frequency-specific EQ that boosts footsteps while controlling bass; (3) Separate limiter and boost controls you can fine-tune; (4) Spatial widening for better positional audio. It's the difference between a hammer and a precision tool.
