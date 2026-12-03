"""pitch: blind f0 tracking and given-answer checks of which pitches actually sound.

Every function here *reports* a measurement; none returns a pass/fail verdict — Tactus reports,
not blocks (see `docs/design.md`'s "驗證與觀察"). Each analysis takes `audio` in Tactus's
`(frames,)` or `(frames, channels)` float layout and `sample_rate`; multi-channel input is
summed to mono, as in `spectral`. `ANALYSES` lists the public analyses; each carries a
`revision` int, bumped only when a result's meaning changes.

`pyin` is the one blind estimate: probabilistic YIN, monophonic, with an octave failure
mode its own probabilities do not flag. `note_check` and `pitch_class_fit` take the work's
own answer (notes, pitch-class sets) and measure how well the sound agrees with it, which
sidesteps that failure and shows where a blind estimate went wrong. Definitions, units and
measured limits are maintained in docs/analysis.md.

Reads: numpy · _features · _partials · _pyin · timing.frame_of
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from ...timing import frame_of
from . import _features, _pyin
from ._partials import (
    _db,
    _hz,
    _partial_cents,
    _peak_near,
    _pick_pitches,
    _rms,
    _silent_note,
    _spectrum,
)
from ._revision import revision as _revision
from ._schema import describe as _describe

_DRIFT_PERIODS = 4.0
_DRIFT_START_SHARE = 0.25


def _finite(name: str, value: Any) -> float:
    number = (
        math.nan
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.number))
        else float(value)
    )
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number")
    return number


def _window(index: int, item: Mapping, frames: int, rate: int, kind: str) -> tuple[int, int]:
    start = _finite(f"{kind}[{index}].start_s", item["start_s"])
    end = _finite(f"{kind}[{index}].end_s", item["end_s"])
    if not 0 <= start < end <= frames / rate:
        raise ValueError(f"{kind}[{index}]: require 0 <= start_s < end_s <= input duration")
    first, last = frame_of(start, rate), frame_of(end, rate)
    if last - first < 8:
        raise ValueError(f"{kind}[{index}]: window must contain at least eight samples")
    return first, last


def _records(items: Any, kind: str, required: tuple[str, ...]) -> list[Mapping]:
    listed = not isinstance(items, (str, bytes, Mapping)) and isinstance(items, Sequence)
    if not listed:
        raise ValueError(f"{kind} must be a list of objects")
    for i, item in enumerate(items):
        missing = [key for key in required if not isinstance(item, Mapping) or key not in item]
        if missing:
            raise ValueError(f"{kind}[{i}] must be an object with {', '.join(required)}")
    return list(items)



@_revision(1)
@_describe
def pyin(
    audio: np.ndarray,
    sample_rate: int,
    *,
    fmin: float = 40.0,
    fmax: float = 2000.0,
    frame_length: int = 4096,
    hop: int = 256,
    resolution: float = 0.1,
    max_transition_rate: float = 35.92,
    switch_prob: float = 0.01,
) -> dict[str, Any]:
    """Blind fundamental-frequency track of one melodic line (probabilistic YIN).

    Follows librosa's `pyin`: YIN's cumulative mean normalised difference per frame, a beta
    prior (2, 18) over 100 thresholds and a Boltzmann prior over troughs give candidate
    probabilities on a pitch grid `resolution` semitones apart, and a voiced/unvoiced Viterbi
    path restricts pitch jumps to `max_transition_rate` semitones per second and voicing
    switches to `switch_prob` per frame. Frames are centred and zero-padded (frame j is
    centred at j*hop/sample_rate); channels are summed; no resampling or normalisation.
    Needs `fmin < fmax <= sample_rate/2` and `sample_rate/fmin < frame_length - 1`;
    use `frame_length` of at least two periods of `fmin` for a stable low end.

    This is a blind, monophonic estimate. It is reliable on ordinary monophonic material
    (clean and missing-fundamental tones, vibrato, glides, electric bass, piano, Rhodes,
    trumpet: median error within about 11 cents, no octave errors in the measured set) but
    confidently wrong, by an octave, when the fundamental is weak relative to the octave
    above or when a sub-octave layer is louder than the fundamental. `voiced_prob` does not
    flag those cases: it stayed high on the wrong frames. It is not a chord, key or
    multi-voice estimate. When the work knows the intended notes, use `note_check` to
    examine the octave instead of trusting this track.

    Returns:
        times_s (seconds): frame centres j*hop/sample_rate, input start = 0.
        f0_hz (Hz): estimated fundamental per frame; NaN (JSON null) when unvoiced.
        midi (semitones): 69 + 12*log2(f0_hz/440); NaN when unvoiced.
        voiced (bool): the Viterbi voicing decision per frame.
        voiced_prob (0..1): total candidate probability the frame is voiced, before decoding.
        voiced_share (0..1): share of frames decoded as voiced.
        median_midi (semitones): median `midi` over voiced frames; null when none.
        fmin_hz (Hz), fmax_hz (Hz): the frequency range actually used.
        frame_length (samples), hop_samples (samples): the framing actually used.
        resolution_semitones (semitones): pitch-grid spacing used.
        max_transition_rate (semitones/s): fastest pitch movement allowed between frames.
        switch_prob (probability): per-frame voicing switch probability used.
    """
    x = _features.mono(audio, sample_rate, average=False)
    _features.positive_int("frame_length", frame_length)
    _features.positive_int("hop", hop)
    for name, value in (("fmin", fmin), ("fmax", fmax), ("resolution", resolution),
                        ("max_transition_rate", max_transition_rate),
                        ("switch_prob", switch_prob)):
        _finite(name, value)
    if not 0 < fmin < fmax <= sample_rate / 2:
        raise ValueError("require 0 < fmin < fmax <= sample_rate / 2")
    if sample_rate / fmin >= frame_length - 1:
        raise ValueError("frame_length is too short for fmin: need sample_rate/fmin < frame_length-1")
    if not 0.01 <= resolution <= 1:
        raise ValueError("resolution must be between 0.01 and 1 semitone")
    if max_transition_rate <= 0:
        raise ValueError("max_transition_rate must be positive")
    if not 0 < switch_prob < 1:
        raise ValueError("switch_prob must be between 0 and 1 (exclusive)")
    bins = math.floor(12 * math.ceil(1.0 / resolution) * math.log2(fmax / fmin)) + 1
    width = round(max_transition_rate * 12 * hop / sample_rate) * math.ceil(1.0 / resolution) + 1
    if bins < 2 or width > bins:
        raise ValueError("the fmin..fmax range is too narrow for max_transition_rate and hop")
    track = _pyin.pyin(
        x,
        sample_rate,
        fmin=float(fmin),
        fmax=float(fmax),
        frame_length=int(frame_length),
        hop=int(hop),
        resolution=float(resolution),
        max_transition_rate=float(max_transition_rate),
        switch_prob=float(switch_prob),
    )
    voiced = track["voiced"]
    f0 = track["f0"]
    midi = np.where(voiced, 69.0 + 12.0 * np.log2(np.where(voiced, f0, 440.0) / 440.0), np.nan)
    return {
        "times_s": (np.arange(len(f0)) * hop / sample_rate).tolist(),
        "f0_hz": f0.tolist(),
        "midi": midi.tolist(),
        "voiced": voiced.tolist(),
        "voiced_prob": track["voiced_prob"].tolist(),
        "voiced_share": float(voiced.mean()),
        "median_midi": float(np.median(midi[voiced])) if voiced.any() else None,
        "fmin_hz": float(fmin),
        "fmax_hz": float(fmax),
        "frame_length": int(frame_length),
        "hop_samples": int(hop),
        "resolution_semitones": float(resolution),
        "max_transition_rate": float(max_transition_rate),
        "switch_prob": float(switch_prob),
    }


@_revision(1)
@_describe
def note_check(
    audio: np.ndarray,
    sample_rate: int,
    *,
    notes: Sequence[Mapping[str, float]] = (),
    harmonics: int = 8,
    search_cents: float = 50.0,
) -> dict[str, Any]:
    """Measure whether given notes sound at the expected octave, and how in tune they are.

    `notes` is a list of `{"start_s": ..., "end_s": ..., "midi": ...}` (input seconds, end
    exclusive, rounded to the nearest sample; fractional MIDI allowed, A4 = 69 = 440 Hz).
    From the CLI pass it as JSON: `--notes '[{"start_s": 0.1, "end_s": 0.6, "midi": 45}]'`.
    An empty list returns no records. For each note one zero-padded Hann spectrum of the
    window is taken and the peak nearest each expected partial h*f (h = 1..`harmonics`) is
    located within max(+-`search_cents`, +-2 bins of the window's own resolution), never
    reaching past 45% of the gap to the neighbouring partial. Partials above Nyquist count
    as absent. Choose a window of the steady part of the note, several periods of its
    lowest partial long: a window that includes a neighbouring note measures that too.
    Channels are summed; an all-zero window gives null in every number. Nothing here is a
    verdict; read the numbers as follows.

    Returns:
        notes (records): one per input note, in input order.
            start_s, end_s (seconds): the window actually used after sample rounding.
            midi (semitones): the expected note, echoed.
            sub_octave_db (dB): RMS of the odd multiples of f/2 (f/2, 3f/2, ...; the first
                harmonics/2 of them) minus RMS of the first harmonics/2 partials. These
                components exist only if a note an octave lower sounds. Measured: -100 to
                -154 dB on clean notes, +0.1 dB with a sub-octave layer in every register.
                Near 0 dB or above means the octave below is present (or the window holds
                a lower neighbour).
            odd_minus_even_db (dB): RMS of the odd partials minus the even partials of the
                expected note. Piano and Rhodes at the right octave: +4 to +31 dB; the same
                notes checked against labels an octave too low: -34 to -78 dB (their
                odd partials of the label are the even ones of the true note); a bass whose
                fundamental is weak: -22 dB. Electric bass is near 0. Strongly negative
                means the sound is an octave above the label; it is uninformative for tones
                whose even partials are naturally strong.
            fundamental_db (dB): first partial minus the RMS of all `harmonics` partials.
                -115 dB or lower when the fundamental is missing; near 0 or above when
                it dominates.
            cents (cents): magnitude-weighted mean offset of the partials within 30 dB of
                the strongest from their expected positions; positive when sharp. Valid
                with a missing fundamental. null when no partial is present.
            cents_start, cents_body (cents): the same measure on the first 25% of the
                window and on the remaining 75%; their difference is pitch drift (a scoop
                into the note). Each needs at least 4 periods of the expected f0 else null.
        harmonics (count): partials per note actually used.
        search_cents (cents): peak search half-width used.
    """
    x = _features.mono(audio, sample_rate, average=False)
    _features.positive_int("harmonics", harmonics)
    if harmonics < 2:
        raise ValueError("harmonics must be at least 2")
    search = _finite("search_cents", search_cents)
    if search <= 0:
        raise ValueError("search_cents must be positive")
    h = int(harmonics)
    half = h // 2
    out = []
    for i, item in enumerate(_records(notes, "notes", ("start_s", "end_s", "midi"))):
        midi = _finite(f"notes[{i}].midi", item["midi"])
        first, last = _window(i, item, len(x), sample_rate, "notes")
        f = _hz(midi)
        segment = x[first:last]
        if not segment.any():
            out.append(_silent_note(first, last, sample_rate, midi))
            continue
        spectrum, freqs, resolution = _spectrum(segment, sample_rate)
        harm = np.array(
            [_peak_near(spectrum, freqs, k * f, resolution, search, f)[0] for k in range(1, h + 1)]
        )
        subs = np.array(
            [
                _peak_near(spectrum, freqs, (2 * k + 1) * f / 2, resolution, search, f / 2)[0]
                for k in range(half)
            ]
        )
        cut = int(_DRIFT_START_SHARE * len(segment))
        drift = {}
        for name, part in (("cents_start", segment[:cut]), ("cents_body", segment[cut:])):
            long_enough = len(part) >= 8 and len(part) / sample_rate >= _DRIFT_PERIODS / f
            drift[name] = (
                _partial_cents(part, sample_rate, f, h, search) if long_enough else math.nan
            )
        out.append(
            {
                "start_s": first / sample_rate,
                "end_s": last / sample_rate,
                "midi": midi,
                "sub_octave_db": _db(_rms(subs)) - _db(_rms(harm[:half])),
                "odd_minus_even_db": _db(_rms(harm[0::2])) - _db(_rms(harm[1::2])),
                "fundamental_db": _db(harm[0]) - _db(_rms(harm)),
                "cents": _partial_cents(segment, sample_rate, f, h, search),
                **drift,
            }
        )
    return {"notes": out, "harmonics": h, "search_cents": search}



@_revision(1)
@_describe
def pitch_class_fit(
    audio: np.ndarray,
    sample_rate: int,
    *,
    spans: Sequence[Mapping[str, Any]] = (),
    fmin: float = 50.0,
    fmax: float = 2000.0,
    harmonics: int = 8,
    max_pitches: int = 8,
) -> dict[str, Any]:
    """Estimate which pitches sound in given spans and how much of that lies in a pitch-class set.

    `spans` is a list of `{"start_s": ..., "end_s": ..., "pitch_classes": [..]}`: input
    seconds (end exclusive, rounded to samples) and integer pitch classes 0-11 with C = 0
    (D = 2, A = 9). From the CLI pass JSON: `--spans '[{"start_s": 0, "end_s": 2,
    "pitch_classes": [7, 10, 2]}]'`. An empty list returns no records.

    Per span, one zero-padded Hann magnitude spectrum (scaled so a sine of amplitude A peaks
    at A) is searched by iterative harmonic-salience picking, a simplified Klapuri-style
    method: salience(p) = sum over h = 1..`harmonics` of S(h*f_p)/h, where S is the largest
    magnitude within +-40 cents (or 2 bins of the window's resolution, if wider) of the
    partial, for every equal-tempered semitone p (A4 = 440 Hz) from `fmin` to `fmax`. The
    pitch with the highest salience is taken, then every partial of it up to Nyquist is
    zeroed in a working copy of the spectrum, and the search repeats until `max_pitches` are
    picked or the best remaining salience falls below 1/30 of the first pick's. Because a
    pitch's own partials are removed with it, one harmonic note does not leak into other
    pitch classes. Channels are summed; the pitch grid is absolute, so material tuned far
    from A440 spreads across neighbours.

    This is an estimate of what sounds, not a chord, key or voicing detector: shared
    partials (octaves, fifths) can hide a quieter note under a louder one, which usually
    lands in the same or a related class. Use windows that hold one chord.

    Returns:
        spans (records): one per input span, in input order.
            start_s, end_s (seconds): the window actually used after sample rounding.
            pitch_classes (list): the requested set, echoed.
            pitches (records): the picks in order of selection, each with midi (integer
                MIDI note), pitch_class (0-11) and salience (amplitude units: partial
                magnitudes weighted by 1/h; comparable within and across spans of one
                signal).
            inside_share (0..1): salience of picks whose class is in the set divided by
                the total picked salience; null when nothing was picked (silence).
            outside (records): classes not in the set that received salience, each with
                pitch_class and share (that salience over the total), largest first.
        fmin_hz (Hz), fmax_hz (Hz): the pitch search range used.
        harmonics (count): partials summed per pitch.
        max_pitches (count): picks allowed per span.
    """
    x = _features.mono(audio, sample_rate, average=False)
    for name, value in (("fmin", fmin), ("fmax", fmax)):
        _finite(name, value)
    nyquist = sample_rate / 2
    if not 0 < fmin < fmax < nyquist:
        raise ValueError("require 0 < fmin < fmax < sample_rate / 2")
    _features.positive_int("harmonics", harmonics)
    _features.positive_int("max_pitches", max_pitches)
    h = int(harmonics)
    lowest = math.ceil(69 + 12 * math.log2(fmin / 440.0) - 1e-9)
    highest = math.floor(69 + 12 * math.log2(fmax / 440.0) + 1e-9)
    grid = np.arange(lowest, highest + 1)
    out = []
    for i, item in enumerate(_records(spans, "spans", ("start_s", "end_s", "pitch_classes"))):
        classes = item["pitch_classes"]
        valid = (
            not isinstance(classes, (str, bytes))
            and isinstance(classes, Sequence)
            and all(
                isinstance(c, (int, np.integer)) and not isinstance(c, (bool, np.bool_))
                and 0 <= c <= 11
                for c in classes
            )
        )
        if not valid:
            raise ValueError(f"spans[{i}].pitch_classes must be a list of integers 0-11")
        wanted = {int(c) for c in classes}
        first, last = _window(i, item, len(x), sample_rate, "spans")
        picks = _pick_pitches(x[first:last], sample_rate, grid, h, int(max_pitches))
        total = sum(s for _, s in picks)
        by_class: dict[int, float] = {}
        for midi, salience in picks:
            by_class[midi % 12] = by_class.get(midi % 12, 0.0) + salience
        out.append(
            {
                "start_s": first / sample_rate,
                "end_s": last / sample_rate,
                "pitch_classes": sorted(wanted),
                "pitches": [
                    {"midi": int(m), "pitch_class": int(m % 12), "salience": float(s)}
                    for m, s in picks
                ],
                "inside_share": (
                    sum(s for c, s in by_class.items() if c in wanted) / total if total > 0 else None
                ),
                "outside": [
                    {"pitch_class": int(c), "share": float(s / total)}
                    for c, s in sorted(by_class.items(), key=lambda kv: -kv[1])
                    if c not in wanted
                ],
            }
        )
    return {
        "spans": out,
        "fmin_hz": float(fmin),
        "fmax_hz": float(fmax),
        "harmonics": h,
        "max_pitches": int(max_pitches),
    }




ANALYSES = (pyin, note_check, pitch_class_fit)
