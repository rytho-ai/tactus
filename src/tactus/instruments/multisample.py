"""Multisample: play one instrument from a few recorded notes, each note from the nearest.

Self-contained: copy this file into a work and change it freely. A zone is an
`(audio, root)` pair: a recording (mono `(frames,)` or `(frames, channels)`) and the MIDI
pitch it really sounds at, cents included, as you measured it. Each note is played by
`sampler.note` from the zone whose root is nearest, so no recording is repitched far and
the timbre stays closer to the instrument. A monophonic line (a bass) can cut the ringing
note where the next begins; a polyphonic part lets notes overlap. `shifted_zone` makes a
missing zone by formant-preserving pitch shift; `legato` gives the note lengths a mono
line is played at.

Reads: numpy · tactus.instruments.sampler · tactus.timing.frame_of · pytimestretch (shifted_zone only)
"""

from __future__ import annotations

import numpy as np

from tactus.instruments import sampler
from tactus.timing import frame_of

__all__ = ["legato", "play", "shifted_zone"]


def shifted_zone(audio, root, semitones, sample_rate):
    """A made zone: `audio` pitch-shifted by `semitones` keeping its formants, as `(audio, root + semitones)`.

    Use it to fill a gap between recorded notes with a small shift instead of a large
    resample. Needs `pytimestretch` (imported here, so the rest of the module does not).
    """
    import pytimestretch

    shifted = pytimestretch.pitch_shift(
        np.asarray(audio, dtype=np.float64), sample_rate, semitones=semitones, formants="preserve"
    )
    return np.asarray(shifted, dtype=np.float64), root + semitones


def legato(notes, legato_s):
    """The note lengths a monophonic line is played at: sorted by start, each note held to the next one's start.

    A note is extended to end exactly where the next begins when that gap is shorter than
    its duration plus `legato_s`; otherwise it keeps its own duration. Notes are
    `(start_s, pitch, duration_s, velocity)`. The result also suits a DAW export of the line.
    """
    ordered = sorted(notes, key=lambda n: n[0])
    out = []
    for i, (start_s, pitch, duration_s, velocity) in enumerate(ordered):
        if i + 1 < len(ordered):
            gap = ordered[i + 1][0] - start_s
            if gap < duration_s + legato_s:
                duration_s = gap
        out.append((start_s, pitch, duration_s, velocity))
    return out


def play(
    notes,
    zones,
    sample_rate,
    *,
    frames,
    mono=False,
    legato_s=0.0,
    cut_fade_s=0.008,
    attack_s=0.003,
    release_s=0.08,
):
    """Render a part: `notes` are `(start_s, pitch, duration_s, velocity)`, `zones` are `(audio, root)` pairs.

    Every note is made by `sampler.note` from the zone with the nearest root (the first
    wins a tie) and added at `frame_of(start_s)`; anything past `frames` is cut. With
    `mono=True` the notes first pass through `legato(notes, legato_s)` and each sound is
    cut at the next note's start with a linear fade of `cut_fade_s` ending there, so only
    one note sounds at a time. The output is `(frames,)` when every zone is mono, otherwise
    `(frames, channels)` with mono zones sent to every channel.
    """
    zones = [(np.asarray(audio, dtype=np.float64), float(root)) for audio, root in zones]
    if not zones:
        raise ValueError("zones must contain at least one (audio, root) pair")
    channels = max((a.shape[1] for a, _ in zones if a.ndim == 2), default=0)
    out = np.zeros((frames, channels) if channels else (frames,))
    ordered = legato(notes, legato_s) if mono else sorted(notes, key=lambda n: n[0])
    for i, (start_s, pitch, duration_s, velocity) in enumerate(ordered):
        begin = frame_of(start_s, sample_rate)
        if begin >= frames or begin < 0:
            continue
        audio, root = min(zones, key=lambda zone: abs(zone[1] - pitch))
        sound = sampler.note(
            audio, sample_rate, pitch, duration_s, velocity, root=root,
            attack_s=attack_s, release_s=release_s,
        )
        if mono and i + 1 < len(ordered):
            gap = frame_of(ordered[i + 1][0], sample_rate) - begin
            if 0 < gap < len(sound):
                fade = min(frame_of(cut_fade_s, sample_rate), gap)
                sound = sound[:gap].copy()
                if fade > 0:
                    ramp = np.linspace(1.0, 0.0, fade)
                    sound[-fade:] *= ramp[:, None] if sound.ndim == 2 else ramp
        if channels and sound.ndim == 1:
            sound = np.repeat(sound[:, None], channels, axis=1)
        elif channels and sound.shape[1] != channels:
            raise ValueError("stereo zones must share one channel count")
        end = min(frames, begin + len(sound))
        out[begin:end] += sound[: end - begin]
    return out
