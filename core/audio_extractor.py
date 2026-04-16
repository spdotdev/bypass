"""
Audio extraction from video/audio files and real-time playback.

Uses ffmpeg-python for video demuxing, librosa for audio loading,
and sounddevice for low-latency chunk-level output needed for real-time DSP.
"""

from __future__ import annotations

import os
import queue
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Callable, Optional

import ffmpeg
import numpy as np
import sounddevice as sd
import soundfile as sf

BLOCK_SIZE = 2048  # samples per callback chunk

VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".wmv"}
# soundfile handles these natively without ffmpeg
SOUNDFILE_EXTS = {".wav", ".flac", ".ogg", ".aiff", ".aif"}


def _ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def extract_audio(file_path: str) -> tuple[np.ndarray, int]:
    """
    Load audio from a video or audio file.

    - wav/flac/ogg: loaded directly with soundfile (no ffmpeg needed).
    - mp3/aac and other audio: loaded via soundfile with fallback to librosa.
    - Video (mp4/mkv/etc): demuxed to a temp WAV via ffmpeg, then loaded.

    Returns:
        (audio, sample_rate) where audio is float32 mono ndarray normalised to [-1, 1].
    Raises:
        RuntimeError with a user-friendly message on failure.
    """
    path = Path(file_path)
    ext = path.suffix.lower()

    if ext in VIDEO_EXTS:
        if not _ffmpeg_available():
            raise RuntimeError(
                "ffmpeg is not installed or not on PATH.\n\n"
                "Video import requires ffmpeg. Install it with:\n"
                "  winget install ffmpeg\n\n"
                "Or download from https://ffmpeg.org/download.html and add to PATH.\n\n"
                "Audio files (.wav, .mp3, .flac) can be imported without ffmpeg."
            )
        return _extract_via_ffmpeg(path)

    # Audio file — try soundfile first (fast, no ffmpeg)
    try:
        return _load_soundfile(path)
    except Exception:
        pass

    # Fallback: librosa (handles mp3 via audioread, may need ffmpeg)
    try:
        import librosa
        audio, sr = librosa.load(str(path), sr=None, mono=True, dtype=np.float32)
        return audio, int(sr)
    except Exception as e:
        if not _ffmpeg_available():
            raise RuntimeError(
                f"Could not load '{path.name}'.\n\n"
                "MP3 and AAC files may require ffmpeg.\n"
                "Install it with:  winget install ffmpeg\n\n"
                f"Original error: {e}"
            ) from e
        raise RuntimeError(f"Could not load '{path.name}': {e}") from e


def _load_soundfile(path: Path) -> tuple[np.ndarray, int]:
    data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    # Mix down to mono
    audio = data.mean(axis=1)
    return audio, int(sr)


def _extract_via_ffmpeg(path: Path) -> tuple[np.ndarray, int]:
    tmp = tempfile.NamedTemporaryFile(suffix="_mono_temp.wav", delete=False)
    tmp.close()
    try:
        (
            ffmpeg
            .input(str(path))
            .output(tmp.name, ac=1, ar=44100, acodec="pcm_s16le", vn=None)
            .overwrite_output()
            .run(quiet=True)
        )
        return _load_soundfile(Path(tmp.name))
    finally:
        os.unlink(tmp.name)


class AudioPlayer:
    """
    Plays a mono float32 audio array in a background thread via sounddevice.

    Feeds raw and DSP-processed chunks to caller-supplied queues so the
    spectrum visualiser can consume them without blocking playback.

    Usage::

        player = AudioPlayer(audio, sr, dsp_fn, raw_q, filtered_q)
        player.play()
        player.set_loop(1.5, 4.5)   # loop between 1.5s and 4.5s
        player.pause()
        player.stop()
    """

    def __init__(
        self,
        audio: np.ndarray,
        sample_rate: int,
        dsp_fn: Callable[[np.ndarray], np.ndarray],
        raw_queue: queue.Queue,
        filtered_queue: queue.Queue,
    ) -> None:
        self._audio = audio.astype(np.float32)
        self._sr = sample_rate
        self._dsp_fn = dsp_fn
        self._raw_q = raw_queue
        self._filtered_q = filtered_queue

        self._pos: int = 0
        self._loop_start: int = 0
        self._loop_end: int = len(audio)
        self._volume: float = 1.0
        self._playing = False
        self._lock = threading.Lock()
        self._stream: Optional[sd.OutputStream] = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def duration(self) -> float:
        return len(self._audio) / self._sr

    @property
    def position(self) -> float:
        return self._pos / self._sr

    def set_volume(self, level: float) -> None:
        """Set playback volume. level is 0.0 (silent) to 1.0 (full)."""
        self._volume = float(np.clip(level, 0.0, 1.0))

    def set_position(self, seconds: float) -> None:
        with self._lock:
            self._pos = int(np.clip(seconds * self._sr, 0, len(self._audio) - 1))

    def set_loop(self, start_s: float, end_s: float) -> None:
        with self._lock:
            self._loop_start = int(np.clip(start_s * self._sr, 0, len(self._audio)))
            self._loop_end = int(np.clip(end_s * self._sr, 0, len(self._audio)))
            if self._loop_start >= self._loop_end:
                self._loop_start = 0
                self._loop_end = len(self._audio)

    def play(self) -> None:
        if self._playing:
            return
        self._playing = True
        self._stream = sd.OutputStream(
            samplerate=self._sr,
            channels=1,
            dtype="float32",
            blocksize=BLOCK_SIZE,
            callback=self._callback,
            finished_callback=self._on_finished,
        )
        self._stream.start()

    def pause(self) -> None:
        self._playing = False
        if self._stream and self._stream.active:
            self._stream.stop()

    def stop(self) -> None:
        self._playing = False
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        with self._lock:
            self._pos = self._loop_start

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _callback(
        self,
        outdata: np.ndarray,
        frames: int,
        _time,
        _status,
    ) -> None:
        with self._lock:
            start = self._pos
            end = start + frames

            if end >= self._loop_end:
                # Wrap around to loop start
                first = self._audio[start : self._loop_end]
                remain = frames - len(first)
                second = self._audio[self._loop_start : self._loop_start + remain]
                chunk = np.concatenate([first, second])
                self._pos = self._loop_start + remain
            else:
                chunk = self._audio[start:end]
                self._pos = end

        if len(chunk) < frames:
            chunk = np.pad(chunk, (0, frames - len(chunk)))

        raw = chunk.copy()
        filtered = self._dsp_fn(chunk)

        # Non-blocking puts — drop if queues are full (visualiser is slow)
        try:
            self._raw_q.put_nowait(raw)
        except queue.Full:
            pass
        try:
            self._filtered_q.put_nowait(filtered)
        except queue.Full:
            pass

        outdata[:, 0] = filtered * self._volume if self._playing else np.zeros(frames, dtype=np.float32)

    def _on_finished(self) -> None:
        self._playing = False
