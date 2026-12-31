"""Deterministic monitoring operations and a registry for project-specific views.

Inputs use finite real (frames,) or (frames, channels) arrays at a positive
integer sample rate in Hz. Results are independent float64 arrays without
normalization, preserving channel layout. Trimming and playback speed can
change the frame count. Filters can change phase.
"""

import math
from collections.abc import Callable
from functools import partial
from typing import overload

import numpy as np

from .. import process as dsp
from .._excerpt import passage_bounds, resolve_range
from ._view_registry import ViewRegistry

__all__ = [
    "ViewRegistry",
    "apply",
    "bandpass",
    "difference",
    "high_shelf",
    "highpass",
    "left",
    "low_shelf",
    "lowpass",
    "mid",
    "mono",
    "notch",
    "peak",
    "reverse",
    "right",
    "side",
    "speed",
    "stretch",
    "tempo",
    "trim",
    "varispeed",
]


_Effect = Callable[[np.ndarray, int], np.ndarray]


def apply(
    audio: np.ndarray, sample_rate: int, *effects: _Effect | list[_Effect] | tuple[_Effect, ...]
) -> np.ndarray:
    """Run effects in order, passed separately or as one list or tuple.

    Each callable receives (read-only audio, sample_rate) and returns audio
    with the same channel layout. Each step sees the previous step's timeline.
    """
    dsp._rate(sample_rate)
    source = x = dsp._audio(audio)
    steps = effects[0] if len(effects) == 1 and isinstance(effects[0], (list, tuple)) else effects
    for step in steps:
        if not callable(step):
            raise TypeError("each effect must be callable as effect(audio, sample_rate)")
        samples = x.view()
        samples.flags.writeable = False
        x = dsp._audio(step(samples, sample_rate))
        if x.shape[1:] != source.shape[1:]:
            raise ValueError("effects must preserve the channel layout")
    if x is source or not x.flags.writeable or np.shares_memory(source, x):
        return x.copy()
    return x


def trim(start: float, *, end: float | None = None, duration: float | None = None) -> _Effect:
    """Select seconds on the current timeline. Give exactly one of end or duration.

    trim(8, end=10) and trim(8, duration=2) both take [8, 10). As with
    listen.audition, the end is capped at the input length. Empty cuts fail.
    """
    if (end is None) == (duration is None):
        raise ValueError("trim requires exactly one of end or duration")
    start = dsp._scalar(start, "start")
    if duration is not None:
        end = start + dsp._scalar(duration, "duration")
    seconds = resolve_range([start, dsp._scalar(end, "end")])

    def select(audio: np.ndarray, sample_rate: int) -> np.ndarray:
        dsp._rate(sample_rate)
        x = dsp._audio(audio)
        first, stop = passage_bounds(seconds, int(sample_rate), len(x))
        return x[first:stop].copy()

    return select


def tempo(factor: float) -> _Effect:
    """Change playback speed while keeping pitch. A factor of 0.5 doubles duration."""
    return partial(stretch, speed=factor)


def speed(factor: float) -> _Effect:
    """Change playback speed and pitch together. A factor of 0.5 lowers pitch one octave."""
    return partial(varispeed, speed=factor)


def _pass_filter(kind, audio, sample_rate, cutoff_hz):
    if sample_rate is None and cutoff_hz is None:
        frequency = dsp._scalar(audio, "cutoff_hz")
        return partial(_pass_filter, kind, cutoff_hz=frequency)
    if sample_rate is None or cutoff_hz is None:
        raise TypeError(f"use {kind}(hz) or {kind}(audio, sample_rate, cutoff_hz=hz)")
    return dsp.biquad(audio, sample_rate, kind=kind, frequency_hz=cutoff_hz)[0]


@overload
def lowpass(cutoff_hz: float, /) -> _Effect: ...


@overload
def lowpass(audio: np.ndarray, sample_rate: int, *, cutoff_hz: float) -> np.ndarray: ...


def lowpass(
    audio: np.ndarray | float, sample_rate: int | None = None, *, cutoff_hz: float | None = None
) -> np.ndarray | _Effect:
    """Keep lows with a two-pole filter. Pass just the cutoff in Hz to build an effect."""
    return _pass_filter("lowpass", audio, sample_rate, cutoff_hz)


@overload
def highpass(cutoff_hz: float, /) -> _Effect: ...


@overload
def highpass(audio: np.ndarray, sample_rate: int, *, cutoff_hz: float) -> np.ndarray: ...


def highpass(
    audio: np.ndarray | float, sample_rate: int | None = None, *, cutoff_hz: float | None = None
) -> np.ndarray | _Effect:
    """Keep highs with a two-pole filter. Pass just the cutoff in Hz to build an effect."""
    return _pass_filter("highpass", audio, sample_rate, cutoff_hz)


def bandpass(
    audio: np.ndarray, sample_rate: int, *, frequency_hz: float, q: float = 1.0
) -> np.ndarray:
    """Pass a band around frequency_hz at unity center gain. Higher Q narrows it."""
    return dsp.svf(audio, sample_rate, mode="bandpass", cutoff_hz=frequency_hz, q=q)


def notch(
    audio: np.ndarray, sample_rate: int, *, frequency_hz: float, q: float = 1.0
) -> np.ndarray:
    """Reject frequency_hz. Higher Q narrows the rejected band."""
    return dsp.svf(audio, sample_rate, mode="notch", cutoff_hz=frequency_hz, q=q)


def peak(
    audio: np.ndarray, sample_rate: int, *, frequency_hz: float, gain_db: float, q: float = 1.0
) -> np.ndarray:
    """Boost or cut at frequency_hz by gain_db. Higher Q narrows the bell."""
    return dsp.biquad(
        audio, sample_rate, kind="peak", frequency_hz=frequency_hz, gain_db=gain_db, q=q
    )[0]


def low_shelf(
    audio: np.ndarray, sample_rate: int, *, frequency_hz: float, gain_db: float, q: float = 2**-0.5
) -> np.ndarray:
    """Apply gain_db to the low end with the shelf midpoint at frequency_hz."""
    return dsp.biquad(
        audio, sample_rate, kind="low_shelf", frequency_hz=frequency_hz, gain_db=gain_db, q=q
    )[0]


def high_shelf(
    audio: np.ndarray, sample_rate: int, *, frequency_hz: float, gain_db: float, q: float = 2**-0.5
) -> np.ndarray:
    """Apply gain_db to the high end with the shelf midpoint at frequency_hz."""
    return dsp.biquad(
        audio, sample_rate, kind="high_shelf", frequency_hz=frequency_hz, gain_db=gain_db, q=q
    )[0]


def _stereo(audio, sample_rate):
    dsp._rate(sample_rate)
    x = dsp._audio(audio)
    if x.ndim != 2 or x.shape[1] != 2:
        raise ValueError("expected stereo audio shaped (frames, 2)")
    return x


def _both(signal):
    return np.repeat(signal[:, None], 2, axis=1)


def left(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    """Monitor the left channel in both ears. Requires stereo."""
    return _both(_stereo(audio, sample_rate)[:, 0])


def right(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    """Monitor the right channel in both ears. Requires stereo."""
    return _both(_stereo(audio, sample_rate)[:, 1])


def _mid(x):
    return _both(0.5 * x[:, 0] + 0.5 * x[:, 1])


def mid(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    """Monitor (left + right)/2 in both ears. Requires stereo."""
    return _mid(_stereo(audio, sample_rate))


def side(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    """Monitor the side signal S = (left - right) / 2 from stereo input.

    Both output channels carry S, so averaging them to mono preserves S.
    A stereo side component with channels (S, -S) would cancel in mono.
    """
    x = _stereo(audio, sample_rate)
    return _both(0.5 * x[:, 0] - 0.5 * x[:, 1])


def mono(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    """Average all channels and play that mean in every channel. Stereo equals mid."""
    dsp._rate(sample_rate)
    x = dsp._audio(audio)
    if x.ndim == 1:
        return x.copy()
    if x.shape[1] == 2:
        return _mid(x)
    mean = dsp._finite_result(x.mean(axis=1, keepdims=True))
    return np.repeat(mean, x.shape[1], axis=1)


@overload
def reverse() -> _Effect: ...


@overload
def reverse(audio: np.ndarray, sample_rate: int) -> np.ndarray: ...


def reverse(
    audio: np.ndarray | None = None, sample_rate: int | None = None
) -> np.ndarray | _Effect:
    """Reverse frames without swapping channels. Call reverse() to build an effect."""
    if audio is None and sample_rate is None:
        return reverse
    dsp._rate(sample_rate)
    return dsp._audio(audio)[::-1].copy()


def _playback(audio: np.ndarray, sample_rate: int, speed: float) -> tuple[np.ndarray, float, int]:
    """Validate a playback rate and use the same frame boundary for both speed views."""
    dsp._rate(sample_rate)
    x = dsp._audio(audio)
    rate = dsp._scalar(speed, "speed")
    if rate <= 0:
        raise ValueError("speed must be positive")
    duration_frames = len(x) / rate
    if not math.isfinite(duration_frames):
        raise ValueError("playback output is too large")
    # Ignore one division-rounding ULP above an integer duration.
    frames = math.ceil(math.nextafter(duration_frames, 0.0))
    channels = 1 if x.ndim == 1 else x.shape[1]
    if frames > np.iinfo(np.intp).max // (x.dtype.itemsize * channels):
        raise ValueError("playback output is too large")
    return x, rate, frames


def stretch(audio: np.ndarray, sample_rate: int, *, speed: float) -> np.ndarray:
    """Play the full passage at a positive speed ratio while preserving pitch.

    Half speed doubles the duration. The result has ceil(frames / speed)
    frames at the original sample rate and channel layout.
    """
    x, _, frames = _playback(audio, sample_rate, speed)
    if frames == len(x):
        return x.copy()
    if len(x) == 1:
        return np.repeat(x, frames, axis=0)

    import pytimestretch

    # Signalsmith keeps short monitoring excerpts audible, even at double speed.
    y = pytimestretch.time_stretch(
        x, int(sample_rate), duration_ratio=frames / len(x), backend="signalsmith"
    )
    return dsp._finite_result(y)


def varispeed(audio: np.ndarray, sample_rate: int, *, speed: float) -> np.ndarray:
    """Play the complete input at a positive speed ratio, with pitch following speed.

    Output has ceil(frames / speed) frames at the same sample rate, preserving
    channels. Linear interpolation reads at output index * speed and holds the
    last sample for the fractional remainder. Fast rates can alias.
    """
    x, rate, frames = _playback(audio, sample_rate, speed)
    if rate == 1 or not len(x):
        return x.copy()
    position = np.arange(frames, dtype=np.float64) * rate
    grid = np.arange(len(x), dtype=np.float64)
    if x.ndim == 1:
        return dsp._finite_result(np.interp(position, grid, x))
    y = np.empty((frames, x.shape[1]), dtype=np.float64)
    for channel in range(x.shape[1]):
        y[:, channel] = np.interp(position, grid, x[:, channel])
    return dsp._finite_result(y)


def difference(audio: np.ndarray, sample_rate: int, *, reference: np.ndarray) -> np.ndarray:
    """Subtract an aligned reference sample for sample. No gain or delay matching."""
    dsp._rate(sample_rate)
    x, ref = dsp._audio(audio), dsp._audio(reference)
    if x.shape != ref.shape:
        raise ValueError("reference must have the same shape as audio")
    return dsp._finite_result(x - ref)
