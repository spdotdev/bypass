"""
Quick-access filter presets: predefined EQ + dynamics configurations
for common competitive gaming use cases.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class NodeSpec:
    freq: float
    gain_db: float
    q: float
    filter_type: str = "peak"  # "peak" | "hp" | "lp"


@dataclass
class FilterPreset:
    name: str
    description: str
    character: str = ""
    bass_treatment: str = ""
    upper_boost: str = ""
    best_for: str = ""
    nodes: list[NodeSpec] = field(default_factory=list)
    # Dynamics
    limiter_enabled: bool = False
    limiter_db: float = -6.0
    compressor_enabled: bool = False
    compressor_threshold_db: float = -20.0
    compressor_ratio: float = 4.0
    compressor_makeup_db: float = 8.0


FILTER_PRESETS: list[FilterPreset] = [
    FilterPreset(
        name="Footstep General",
        description=(
            "Broad-purpose footstep boost for any FPS. "
            "Cuts bass rumble, lifts mid crunch and high-end snap."
        ),
        character="Aggressive — big cuts + big boosts",
        bass_treatment="\u22128 dB @ 120 Hz",
        upper_boost="+7 dB @ 2.5 kHz, +5 dB @ 6.5 kHz",
        best_for="Any FPS, strong correction",
        nodes=[
            NodeSpec(freq=120.0,  gain_db=-8.0, q=0.8),
            NodeSpec(freq=800.0,  gain_db=3.0,  q=1.0),
            NodeSpec(freq=2500.0, gain_db=7.0,  q=1.4),
            NodeSpec(freq=6500.0, gain_db=5.0,  q=1.4),
        ],
    ),
    FilterPreset(
        name="Footstep Focus",
        description=(
            "Boosts 1–4 kHz frequencies where footsteps, reloads, and movement sounds occur. "
            "Hear enemies before they see you."
        ),
        character="Subtle lift across 1–4 kHz",
        bass_treatment="HP cut @ 80 Hz",
        upper_boost="+3–4 dB across 1–3.5 kHz",
        best_for="Fine-tuning, already decent mix",
        nodes=[
            NodeSpec(freq=80.0,   gain_db=0.0,  q=0.71, filter_type="hp"),
            NodeSpec(freq=250.0,  gain_db=-2.0, q=0.8),
            NodeSpec(freq=1000.0, gain_db=3.0,  q=1.4),
            NodeSpec(freq=2000.0, gain_db=4.0,  q=1.2),
            NodeSpec(freq=3500.0, gain_db=3.0,  q=1.0),
        ],
    ),
    FilterPreset(
        name="Loudness Limiter",
        description=(
            "Caps sudden loud sounds (explosions, gunshots) at \u22126 dB so you can turn up "
            "volume without damaging your ears."
        ),
        character="Hard ceiling, no EQ coloration",
        bass_treatment="None",
        upper_boost="Hard limit @ \u22126 dB",
        best_for="High-volume play, hearing safety",
        nodes=[],
        limiter_enabled=True,
        limiter_db=-6.0,
    ),
    FilterPreset(
        name="Boost Quiet Sounds",
        description=(
            "Compresses loud sounds while boosting quiet ones. "
            "Footsteps become audible while explosions stay controlled."
        ),
        character="Downward compression + makeup gain",
        bass_treatment="None",
        upper_boost="+2 dB @ 1 kHz + 8 dB makeup gain",
        best_for="Hearing quiet footsteps in noisy environments",
        nodes=[
            NodeSpec(freq=1000.0, gain_db=2.0, q=1.0),
        ],
        compressor_enabled=True,
        compressor_threshold_db=-20.0,
        compressor_ratio=4.0,
        compressor_makeup_db=8.0,
    ),
    FilterPreset(
        name="Tactical Mode",
        description=(
            "Enhances bass and mids for reload sounds and gunfire positioning. "
            "Great for action games."
        ),
        character="Warm bass + punchy mids",
        bass_treatment="+3 dB @ 80 Hz, +2 dB @ 200 Hz",
        upper_boost="+2 dB @ 800 Hz, +3 dB @ 2.5 kHz",
        best_for="Action games, gunfire positioning",
        nodes=[
            NodeSpec(freq=80.0,   gain_db=3.0, q=0.8),
            NodeSpec(freq=200.0,  gain_db=2.0, q=1.0),
            NodeSpec(freq=800.0,  gain_db=2.0, q=1.2),
            NodeSpec(freq=2500.0, gain_db=3.0, q=1.0),
        ],
    ),
    FilterPreset(
        name="Spatial Awareness",
        description=(
            "Balanced mid-range boost for directional audio cues. "
            "Ideal for battle royale games."
        ),
        character="Balanced mid-range",
        bass_treatment="HP cut @ 60 Hz",
        upper_boost="+2–3 dB across 700 Hz–3 kHz",
        best_for="Battle royale, directional cues",
        nodes=[
            NodeSpec(freq=60.0,   gain_db=0.0, q=0.71, filter_type="hp"),
            NodeSpec(freq=700.0,  gain_db=2.0, q=0.9),
            NodeSpec(freq=1500.0, gain_db=3.0, q=0.9),
            NodeSpec(freq=3000.0, gain_db=2.0, q=1.2),
        ],
    ),
    FilterPreset(
        name="Spatial Widening",
        description=(
            "HRTF-inspired EQ coloration for enhanced positional audio. "
            "Better directional cues and perceived stereo width."
        ),
        character="HRTF-inspired coloration",
        bass_treatment="\u22122 dB @ 500 Hz",
        upper_boost="+4 dB @ 3 kHz, +3 dB @ 8 kHz",
        best_for="Positional audio, stereo width",
        nodes=[
            NodeSpec(freq=500.0,  gain_db=-2.0, q=0.8),
            NodeSpec(freq=3000.0, gain_db=4.0,  q=2.0),
            NodeSpec(freq=8000.0, gain_db=3.0,  q=1.5),
        ],
    ),
    FilterPreset(
        name="Narrow",
        description=(
            "Focuses audio to the 300 Hz–6 kHz game-audio band. "
            "Cuts low rumble and high hiss to isolate tactical sound cues."
        ),
        character="Bandpass focus",
        bass_treatment="HP cut @ 300 Hz",
        upper_boost="LP cut @ 6 kHz",
        best_for="Noise isolation, tactical sounds",
        nodes=[
            NodeSpec(freq=300.0,  gain_db=0.0, q=0.71, filter_type="hp"),
            NodeSpec(freq=6000.0, gain_db=0.0, q=0.71, filter_type="lp"),
        ],
    ),
]
