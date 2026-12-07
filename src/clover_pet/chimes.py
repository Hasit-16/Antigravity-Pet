"""Subtle synthesized notification chimes for Antigravity Pet."""

from __future__ import annotations

import io
import math
import struct
import sys
import wave
from functools import lru_cache
from pathlib import Path

from .config import config_dir


def _build_tone_wav(notes: list[tuple[float, float]], sample_rate: int = 22050, volume: float = 0.65) -> bytes:
    """Synthesize a warm bell-like PCM WAV chime with a short DAC-wake lead-in."""
    frames = bytearray()
    # Short silence lead-in prevents Windows audio hardware sleep from clipping the first note.
    lead_in_samples = int(sample_rate * 0.12)
    frames.extend(b"\x00\x00" * lead_in_samples)

    for freq, dur_sec in notes:
        count = max(1, int(sample_rate * dur_sec))
        attack = max(1, int(sample_rate * 0.012))
        for i in range(count):
            t = i / sample_rate
            if i < attack:
                env = i / attack
            else:
                # Smooth exponential bell decay
                env = math.exp(-5.5 * ((i - attack) / max(1, count - attack)))
            fundamental = math.sin(2.0 * math.pi * freq * t)
            harmonic = 0.25 * math.sin(2.0 * math.pi * (freq * 2.0) * t)
            sample = (fundamental + harmonic) * 0.8 * env * volume
            frames.extend(struct.pack("<h", int(max(-1.0, min(1.0, sample)) * 32767)))

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))
    return buf.getvalue()


@lru_cache(maxsize=8)
def get_chime_wav(kind: str) -> bytes | None:
    """Return cached WAV bytes for `review`, `waiting`, or `task_failed`."""
    if kind == "review":
        return _build_tone_wav([(587.33, 0.13), (880.00, 0.34)])  # D5 -> A5
    if kind == "waiting":
        return _build_tone_wav([(659.25, 0.12), (783.99, 0.28)])  # E5 -> G5
    if kind == "task_failed":
        return _build_tone_wav([(392.00, 0.15), (293.66, 0.34)])  # G4 -> D4
    return None


def _ensure_chime_file(kind: str) -> Path | None:
    wav_bytes = get_chime_wav(kind)
    if wav_bytes is None:
        return None
    out_dir = config_dir() / "chimes"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{kind}.wav"
    try:
        if not path.exists() or path.read_bytes() != wav_bytes:
            path.write_bytes(wav_bytes)
    except OSError:
        path.write_bytes(wav_bytes)
    return path


def play_chime(kind: str) -> bool:
    """Play a soft notification chime asynchronously on Windows."""
    if sys.platform != "win32":
        return False
    wav_path = _ensure_chime_file(kind)
    if wav_path is None:
        return False
    try:
        import winsound

        # CPython's winsound rejects SND_MEMORY | SND_ASYNC; SND_FILENAME | SND_ASYNC works reliably.
        winsound.PlaySound(str(wav_path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return True
    except (RuntimeError, ImportError):
        return False
