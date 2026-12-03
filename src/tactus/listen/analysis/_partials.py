"""_partials: harmonic-partial measurement helpers behind `pitch.note_check` and `pitch_class_fit`.

Zero-padded Hann spectra, interpolated peak probes around expected partials, the
magnitude-weighted cents offset of a note's partials, a sparse-table range maximum, and
the iterative salience picker with partial cancellation. Private to `pitch`; nothing here
is a public analysis.

Reads: numpy · scipy.fft
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.fft import rfft

_FLOOR = 1e-12
_PEAK_FRACTION = 0.45  # a probe never reaches past this share of the gap to its neighbour
_PRESENT_DB = -30.0  # partials weaker than the strongest by more than this are not "present"
_FIT_TOLERANCE_CENTS = 40.0
_FIT_STOP = 1.0 / 30.0


def _hz(midi: float) -> float:
    return 440.0 * 2.0 ** ((midi - 69.0) / 12.0)


def _spectrum(segment: np.ndarray, rate: int, *, normalised: bool = False):
    """One zero-padded Hann magnitude spectrum, its frequencies and the window's own resolution."""
    n = len(segment)
    window = np.hanning(n)
    size = 1 << (math.ceil(math.log2(max(n, 1))) + 2)
    magnitude = np.abs(rfft(segment * window, size))
    if normalised:
        magnitude *= 2.0 / max(float(window.sum()), _FLOOR)
    return magnitude, np.fft.rfftfreq(size, 1.0 / rate), rate / n


def _peak_near(spectrum, freqs, f, resolution, cents, spacing):
    """Interpolated peak (amplitude, Hz) near `f`; (0, f) when the neighbourhood is too thin."""
    half = max(f * (2.0 ** (cents / 1200.0) - 1.0), 2.0 * resolution)
    half = min(half, _PEAK_FRACTION * spacing)
    near = np.flatnonzero((freqs >= f - half) & (freqs <= f + half))
    if len(near) < 3:
        return 0.0, f
    i = int(near[np.argmax(spectrum[near])])
    i = min(max(i, 1), len(spectrum) - 2)
    y0, y1, y2 = np.log(spectrum[i - 1 : i + 2] + _FLOOR)
    delta = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2 + _FLOOR)
    amplitude = float(np.exp(y1 - 0.25 * (y0 - y2) * delta))
    return amplitude, float(freqs[i] + delta * (freqs[1] - freqs[0]))


def _db(value: float) -> float:
    return float(20.0 * np.log10(value + _FLOOR))


def _rms(values) -> float:
    return float(np.sqrt(np.mean(np.square(values))))


def _partial_cents(segment, rate, f, harmonics, search_cents) -> float:
    """Magnitude-weighted offset (cents) of the partials within 30 dB of the strongest."""
    spectrum, freqs, resolution = _spectrum(segment, rate)
    peaks = [
        _peak_near(spectrum, freqs, h * f, resolution, search_cents, f)
        for h in range(1, harmonics + 1)
    ]
    top = max(amplitude for amplitude, _ in peaks)
    offsets, weights = [], []
    for h, (amplitude, hz) in enumerate(peaks, start=1):
        if amplitude > top * 10.0 ** (_PRESENT_DB / 20.0):
            offsets.append(1200.0 * math.log2(hz / (h * f)))
            weights.append(amplitude)
    return float(np.average(offsets, weights=weights)) if weights else math.nan


def _silent_note(first, last, rate, midi) -> dict[str, Any]:
    names = ("sub_octave_db", "odd_minus_even_db", "fundamental_db", "cents", "cents_start", "cents_body")
    return {"start_s": first / rate, "end_s": last / rate, "midi": midi, **dict.fromkeys(names, math.nan)}


def _range_max_table(values: np.ndarray) -> list[np.ndarray]:
    levels = [values]
    step = 1
    while 2 * step <= len(values):
        previous = levels[-1]
        levels.append(np.maximum(previous[:-step], previous[step:]))
        step *= 2
    return levels


def _range_max(levels: list[np.ndarray], low: np.ndarray, high: np.ndarray) -> np.ndarray:
    """Maximum over inclusive bin ranges [low, high] using a sparse table."""
    length = high - low + 1
    level = np.floor(np.log2(np.maximum(length, 1))).astype(int)
    result = np.zeros(low.shape)
    for k in np.unique(level):
        pick = level == k
        table = levels[k]
        result[pick] = np.maximum(table[low[pick]], table[high[pick] - (1 << k) + 1])
    return result


def _pick_pitches(segment, rate, grid, harmonics, max_pitches):
    """Iterative salience picking with partial cancellation; returns [(midi, salience)]."""
    magnitude, freqs, resolution = _spectrum(segment, rate, normalised=True)
    df = float(freqs[1] - freqs[0])
    top = len(magnitude) - 1
    nyquist = rate / 2
    tolerance = 2.0 ** (_FIT_TOLERANCE_CENTS / 1200.0) - 1.0

    def bins(f):
        half = np.maximum(f * tolerance, 2.0 * resolution)
        low = np.clip(np.ceil((f - half) / df), 0, top).astype(int)
        high = np.clip(np.floor((f + half) / df), 0, top).astype(int)
        return low, np.maximum(high, low)

    pitch_hz = 440.0 * 2.0 ** ((grid - 69) / 12.0)
    partial_hz = pitch_hz[:, None] * np.arange(1, harmonics + 1)[None, :]
    low, high = bins(partial_hz)
    usable = partial_hz < nyquist
    weights = 1.0 / np.arange(1, harmonics + 1)[None, :]
    working = magnitude.copy()
    picks: list[tuple[int, float]] = []
    for _ in range(max_pitches):
        levels = _range_max_table(working)
        salience = (_range_max(levels, low, high) * weights * usable).sum(axis=1)
        best = int(np.argmax(salience))
        value = float(salience[best])
        if value <= 0 or (picks and value < _FIT_STOP * picks[0][1]):
            break
        picks.append((int(grid[best]), value))
        count = int(nyquist // pitch_hz[best])
        lo, hi = bins(pitch_hz[best] * np.arange(1, count + 1))
        for a, b in zip(lo, hi, strict=True):
            working[a : b + 1] = 0.0
    return picks
