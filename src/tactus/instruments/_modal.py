"""A struck plate assembled from three replaceable, per-note functions.

The player owns timing, random streams and dynamics. The mallet supplies a
force, the plate rings, and the body damps and positions the result.

Reads: numpy · synth.resonators · timing.frame_of · process and synth validation
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from .. import synth
from ..process import _audio, _finite_result, _rate, _scalar
from ..timing import frame_of

_RELEASE_S = 0.65


@dataclass(frozen=True)
class _Note:
    pitch: float
    tuned_hz: float
    velocity: float
    duration_s: float
    sample_rate: int
    frames: int
    pan: float
    rng: np.random.Generator


_Exciter = Callable[[_Note], np.ndarray]
_Stage = Callable[[np.ndarray, _Note], np.ndarray]


def _unit(value, name):
    value = _scalar(value, name)
    if not 0 <= value <= 1:
        raise ValueError(f"{name} must be between 0 and 1")
    return value


def mallet(*, softness: float = 0.38) -> _Exciter:
    """Return exciter(note) producing mono force. Softness 0..1 widens and quiets the attack."""
    softness = _unit(softness, "softness")

    def strike(note):
        sr = note.sample_rate
        force = np.zeros(note.frames)
        # Spread the same impulse over a longer contact and reduce the noisy edge.
        contact = 0.00026 - 0.00012 * note.velocity + 0.001 * softness
        # A pulse spanning multiple cycles can cancel the fundamental on high keys.
        width = max(3, min(round(sr * contact), 1 + int(sr / note.tuned_hz)))
        pulse = np.hanning(width)
        pulse /= pulse.sum()
        force[:width] = pulse[: note.frames]
        count = min(note.frames, round(0.01 * sr))
        edge = note.rng.normal(size=count) * np.exp(-np.arange(count) / (0.0017 * sr))
        force[:count] += edge * 0.023 * (1 - softness) ** 2
        return force

    return strike


def plate(*, glass: float = 0.62) -> _Stage:
    """Return resonator(force, note) producing mono audio. Glass 0..1 adds brightness and sustain."""
    glass = _unit(glass, "glass")

    def ring(force, note):
        force = _samples(force, (note.frames,), "exciter")
        # Two close fundamentals beat slowly under the inharmonic upper modes.
        ratio = np.array([1.0, 1.0032, 2.007, 2.754, 3.016, 4.059, 5.41, 6.82, 8.94, 12.06])
        gain = np.array([0.82, 0.23, 0.34, 0.31, 0.18, 0.24, 0.19, 0.13, 0.09, 0.063])
        gain *= 1 + np.linspace(0, 1, len(ratio)) * (1.7 * glass + 1.6 * note.velocity - 1.95)
        decay = np.array([4.9, 4.1, 2.5, 1.65, 1.82, 1.06, 1.02, 0.68, 0.59, 0.34])
        decay *= (0.68 + 0.61 * glass) * (330 / note.tuned_hz) ** 0.21

        # Ease out the second, clanging pitch in the bass without a register switch.
        low = np.clip((64 - note.pitch) / 19, 0, 1)
        low = low * low * (3 - 2 * low)
        stray = np.abs(ratio - np.rint(ratio)) > 0.1
        gain[stray] *= 1 - 0.89 * low
        decay[stray] *= 1 - 0.65 * low
        ratio[~stray] += low * 0.85 * (np.rint(ratio[~stray]) - ratio[~stray])
        gain[5:] *= 1 - 0.56 * low
        decay[:3] *= 1 - 0.2 * low

        frequencies = note.tuned_hz * ratio
        keep = frequencies < note.sample_rate / 2
        if not keep.any():
            raise ValueError("plate fundamental must be below Nyquist")
        return synth.resonators(
            force,
            note.sample_rate,
            freqs_hz=frequencies[keep],
            decays_s=decay[keep],
            gains=gain[keep],
        )

    return ring


def body(mono: np.ndarray, note: _Note) -> np.ndarray:
    """Damp the mono ring after key-up and pan it into a fresh (note.frames, 2) array."""
    mono = _samples(mono, (note.frames,), "resonator")
    release = np.maximum(np.arange(note.frames) / note.sample_rate - note.duration_s, 0)
    envelope = np.exp(-release / 0.13)
    # Taper the last 10 ms of the natural tail, never an arbitrary delivery cut.
    envelope *= np.clip((_RELEASE_S - release) / 0.01, 0, 1)
    dry = mono * envelope * (330 / note.tuned_hz) ** 0.13
    return dry[:, None] * np.sqrt([1 - note.pan, 1 + note.pan])


def _samples(value, shape, stage):
    audio = _audio(value)
    if audio.shape != shape:
        raise ValueError(f"{stage} must return shape {shape}, got {audio.shape}")
    return audio


_DEFAULT_MALLET = mallet()
_DEFAULT_PLATE = plate()


def modal(
    notes: Sequence[tuple[float, float, float, float]],
    sample_rate: int,
    *,
    frames: int,
    seed: str,
    exciter: _Exciter = _DEFAULT_MALLET,
    resonator: _Stage = _DEFAULT_PLATE,
    body: _Stage = body,
) -> np.ndarray:
    """Render a struck instrument from (start_s, MIDI pitch, duration_s, velocity) notes.

    Return float64 stereo (frames, 2). Notes overlap, velocities are 0..1 and
    fractional pitches are welcome. Each original note index gets a seeded
    random stream, a small tuning variation and a keyboard pan.

    Pass mallet(softness=...) or plate(glass=...) to change one part. Custom
    exciter(note) and resonator(force, note) return mono (note.frames,).
    body(mono, note) returns stereo (note.frames, 2). Each receives the same
    note with pitch, tuned_hz, velocity, duration_s, pan, sample_rate, frames
    and rng. The player applies velocity gain once, after the body.
    """
    _rate(sample_rate)
    sr = int(sample_rate)
    frames = synth._frames(frames)
    if not isinstance(seed, str):
        raise TypeError("seed must be a string")
    for name, part in (("exciter", exciter), ("resonator", resonator), ("body", body)):
        if not callable(part):
            raise TypeError(f"{name} must be callable")
    out = np.zeros((frames, 2))
    for index, event in enumerate(notes):
        if len(event) != 4:
            raise ValueError("notes must be (start_s, pitch, duration_s, velocity)")
        start, pitch, duration, velocity = (
            _scalar(value, name)
            for value, name in zip(event, ("start_s", "pitch", "duration_s", "velocity"))
        )
        if start < 0 or duration <= 0 or not 0 <= pitch <= 127 or not 0 <= velocity <= 1:
            raise ValueError("notes need start_s >= 0, duration_s > 0, pitch 0..127, velocity 0..1")
        onset = frame_of(start, sr)
        if onset >= frames or not velocity:
            continue
        rng = np.random.default_rng([*seed.encode(), index])
        hz = 440 * 2 ** ((pitch - 69 + rng.normal(0, 0.018)) / 12)
        pan = np.clip(0.009 * (pitch - 60) + rng.uniform(-0.09, 0.09), -0.36, 0.36)
        size = round((duration + _RELEASE_S) * sr)
        note = _Note(pitch, hz, velocity, duration, sr, size, pan, rng)
        force = _samples(exciter(note), (size,), "exciter")
        mono = _samples(resonator(force, note), (size,), "resonator")
        stereo = _samples(body(mono, note), (size, 2), "body")
        length = min(size, frames - onset)
        out[onset : onset + length] += velocity**1.17 * stereo[:length]
    return _finite_result(out)
