"""Deterministic monitoring operations and a registry for project-specific views.

Inputs use finite real (frames,) or (frames, channels) arrays at a positive
integer sample rate in Hz. Results are independent float64 arrays without
normalization, preserving channel layout. Stretch and varispeed change the
frame count. Filters can change phase.
"""

import math

import numpy as np

from .. import process as dsp
from ._view_registry import ViewRegistry

__all__ = [
    "ViewRegistry",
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
    "stretch",
    "varispeed",
]


def lowpass(audio: np.ndarray, sample_rate: int, *, cutoff_hz: float) -> np.ndarray:
    """Keep lows with a two-pole filter. Cutoff in Hz must be between zero and Nyquist."""
    return dsp.biquad(audio, sample_rate, kind="lowpass", frequency_hz=cutoff_hz)[0]


def highpass(audio: np.ndarray, sample_rate: int, *, cutoff_hz: float) -> np.ndarray:
    """Keep highs with a two-pole filter. Cutoff in Hz must be between zero and Nyquist."""
    return dsp.biquad(audio, sample_rate, kind="highpass", frequency_hz=cutoff_hz)[0]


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


def reverse(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    """Reverse frame order without swapping channels."""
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
