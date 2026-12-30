"""Physical piano performance model adapted from DAWG (MIT)."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from ..process import _finite_result, _rate
from ..synth import _frames


def piano(
    notes: Sequence[tuple[float, float, float, float]],
    sample_rate: int,
    *,
    frames: int,
    seed: str,
    family: str = "grand",
    parameters=None,
    pedal=(),
    soft_pedal=(),
    tail_s: float = 8.0,
    tail_fade_s: float = 0.25,
) -> np.ndarray:
    """Modelled acoustic piano: `(frames, 2)` float64 from `(start_s, pitch, duration_s, velocity)` tuples, retaining headroom.

    Notes are `(start_s, pitch, duration_s, velocity)` tuples, like instruments.sampler;
    MIDI pitches 21..108 may be fractional, velocity 0..1 (zero is silent).
    Seed is an explicit string; each input note index derives its own strike seed.
    Pedal lanes are chronological `(time_s, 'up'|'half'|'down')` tuples. Sustain
    defers damping until pedal-up/restrike; half pedal adds a 0.5 s decay constant;
    soft pedal is read at onset. Notes overlap without stealing, and frames cuts
    the requested delivery. Controls run every 32 samples; key-off can be up to
    31 samples early. Notes use nearest-frame onset/duration, ties rounded up.

    Family is grand or felt. Parameters override hammer, string, mechanics and
    stereo voicing; see skills/tactus/references/instruments.md for units/ranges. Tail
    defaults retain the source's 8 s per-voice window and final 0.25 s taper;
    state and model-scale amplitude are local to each call. No samples, room
    effects, normalization or shared sympathetic bank. DAWG MIT adaptation:
    _instruments/NOTICE.md and LICENSE.dawg.
    """
    _rate(sample_rate)
    frames = _frames(frames)
    if sample_rate < 8000:
        raise ValueError("piano sample_rate must be at least 8000")
    from .._instruments.performance import render_piano

    return _finite_result(
        render_piano(
            notes,
            int(sample_rate),
            frames=frames,
            seed=seed,
            family=family,
            parameters=parameters,
            pedal=pedal,
            soft_pedal=soft_pedal,
            tail_s=tail_s,
            tail_fade_s=tail_fade_s,
        )
    )
