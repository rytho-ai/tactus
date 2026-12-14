"""Offline listening views for comparing the same passage on its original timeline.

Return new float64 arrays with the input layout and frame count, without gain
normalization. Audio is finite real (frames,) or (frames, channels). Sample rates
are positive integers in Hz. Filters can change phase. ViewRegistry adds project-local recipes.
Built-in views require no model or player.
"""

import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import istft, stft

from .. import dsp
from ._view_registry import ViewRegistry

__all__ = ["ViewRegistry", "attacks", "harmonic", "highpass", "lowpass", "percussive", "side"]


def lowpass(audio: np.ndarray, sample_rate: int, *, cutoff_hz: float) -> np.ndarray:
    """Keep lows with a two-pole filter. Cutoff in Hz must be between zero and Nyquist."""
    return dsp.biquad(audio, sample_rate, kind="lowpass", frequency_hz=cutoff_hz)[0]


def highpass(audio: np.ndarray, sample_rate: int, *, cutoff_hz: float) -> np.ndarray:
    """Keep highs with a two-pole filter. Cutoff in Hz must be between zero and Nyquist."""
    return dsp.biquad(audio, sample_rate, kind="highpass", frequency_hz=cutoff_hz)[0]


def side(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    """Audition (left - right)/2 in both ears. Requires exactly two channels."""
    dsp._rate(sample_rate)
    x = dsp._audio(audio)
    if x.ndim != 2 or x.shape[1] != 2:
        raise ValueError("side requires stereo audio shaped (frames, 2)")
    difference = 0.5 * x[:, 0] - 0.5 * x[:, 1]
    return np.repeat(difference[:, None], 2, axis=1)


def _window_size(sample_rate):
    # About 46 ms at standard rates, with bounded FFT sizes.
    return 2 ** int(np.clip(round(np.log2(sample_rate * 0.046)), 8, 13))


def _percussive_block(channels, size, hop, radius):
    # Share a mask across channels without cancelling out-of-phase transients.
    framing = {"nperseg": size, "noverlap": size - hop}
    _, _, spectrum = stft(channels, **framing)
    magnitude = np.mean(np.abs(spectrum), axis=0)
    # Stable notes persist over time. Short broadband hits span adjacent bins.
    tonal = median_filter(magnitude, size=(1, 2 * radius + 1))
    hits = median_filter(magnitude, size=(17, 1))
    power = hits**2
    total = power + tonal**2
    mask = np.divide(power, total, out=np.zeros_like(power), where=total > 0)
    spectrum *= mask
    return istft(spectrum, **framing)[1]


def percussive(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    """Emphasize short broadband events. Plucks and consonants can leak through."""
    dsp._rate(sample_rate)
    x = dsp._audio(audio)
    if not len(x):
        return x.copy()
    channels = np.atleast_2d(x.T)
    result = np.empty_like(channels)
    # Use a halo for the time median and every overlapping analysis window.
    size = _window_size(sample_rate)
    hop = size // 4
    radius = 8
    context = radius * hop + size
    block = 256 * hop
    for start in range(0, len(x), block):
        stop = min(start + block, len(x))
        left = max(0, start - context)
        part = channels[:, left : stop + context]
        if part.shape[1] < size:
            part = np.pad(part, ((0, 0), (0, size - part.shape[1])))
        wet = _percussive_block(part, size, hop, radius)
        result[:, start:stop] = wet[:, start - left : stop - left]
    return dsp._finite_result(result.T.reshape(x.shape))


def harmonic(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    """Emphasize sustained pitches. Returns the input minus its percussive view."""
    return dsp._finite_result(dsp._audio(audio) - percussive(audio, sample_rate))


def attacks(audio: np.ndarray, sample_rate: int, *, duration_ms: float = 20) -> np.ndarray:
    """Keep tapered windows around detected attacks, silencing gaps without moving audio.

    Duration includes up to 5 ms of lead-in. Overlaps use the larger gain. Detection
    can miss soft hits and merge fast rolls. Positive durations round to at least one sample.
    """
    from .analysis import rhythm

    dsp._rate(sample_rate)
    x = dsp._audio(audio)
    duration = dsp._scalar(duration_ms, "duration_ms")
    if duration <= 0:
        raise ValueError("duration_ms must be positive")
    if not len(x):
        return x.copy()
    width = max(1, round(min(duration / 1000, len(x) / sample_rate + 0.02) * sample_rate))
    lead = min(width // 4, round(0.005 * sample_rate))
    fade = min(lead, round(0.001 * sample_rate))
    window = np.ones(width)
    if fade:
        ramp = np.linspace(0, 1, fade, endpoint=False)
        window[:fade] = ramp
        window[-fade:] = ramp[::-1]
    gain = np.zeros(len(x))
    # Pad both edges for hits on the first and last frames. Detect per channel
    # so that side-only events survive, then apply a single stereo envelope.
    pad = _window_size(sample_rate)
    radius = max(1, round(0.010 * sample_rate))
    for channel in np.atleast_2d(x.T):
        padded = np.pad(channel, pad)
        markers = rhythm.onsets(padded, sample_rate, n_fft=pad // 2, n_mels=48, fmin=0)
        for t in markers["onsets_s"]:
            # Refine the hop-grid marker to a local rise, especially for short windows.
            center = round(t * sample_rate)
            first = max(pad, center - radius)
            last = min(pad + len(x), center + radius + 1)
            if first >= last:
                continue
            rise = np.diff(np.abs(padded[first - 1 : last]))
            start = first + int(rise.argmax()) - pad - lead
            lo, hi = max(0, start), min(len(x), start + width)
            if hi > lo:
                np.maximum(gain[lo:hi], window[lo - start : hi - start], out=gain[lo:hi])
    return x * (gain if x.ndim == 1 else gain[:, None])
