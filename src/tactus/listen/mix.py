"""mix: channel balance, band energy, reference-relative tone and auditory bands.

Measurements preserve channel power, including antiphase material. They describe
the input without ranking the mix. See docs/analysis.md for reference choices.
"""

from __future__ import annotations

import math

import numpy as np
from scipy import signal

from .. import process as dsp
from ._level import window_grid
from ._operations import _finite
from ._revision import revision
from ._schema import describe


def _input(audio, sample_rate):
    dsp._rate(sample_rate)
    x = dsp._audio(audio)
    if not len(x):
        raise ValueError("supply at least one frame")
    return x.reshape(len(x), -1)


@revision(1)
@describe
def panning(audio: np.ndarray, sample_rate: int) -> dict:
    """Measure whole-clip left/right balance without estimating source positions.

    Mono is dual mono. pan (ratio) is (RMS_R - RMS_L)/(RMS_R + RMS_L),
    from -1 left to +1 right. correlation (ratio) is the normalized zero-lag
    dot product without DC removal, null if either channel is silent.
    side_share (fraction) is side power divided by mid plus side power.
    All three are null on silence.
    """
    x = _input(audio, sample_rate)
    if x.shape[1] > 2:
        raise ValueError("panning requires mono or stereo")
    peak = np.max(np.abs(x))
    if not peak:
        return {"pan": None, "correlation": None, "side_share": None}
    left, right = x[:, 0] / peak, x[:, -1] / peak
    l2 = float(left @ left)
    r2 = float(right @ right)
    cross = float(left @ right)
    a, b = math.sqrt(l2), math.sqrt(r2)
    return {
        "pan": (b - a) / (a + b),
        "correlation": float(np.clip(cross / (a * b), -1, 1)) if a and b else None,
        "side_share": float(np.clip(0.5 - cross / (l2 + r2), 0, 1)),
    }


def _vector(values, name):
    x = np.asarray(values)
    if x.ndim != 1 or x.dtype.kind not in "fiu" or not np.isfinite(x).all():
        raise ValueError(f"{name} must be a finite numeric vector")
    return x.astype(float)


def _band_edges(sample_rate, splits_hz):
    nyquist = sample_rate / 2
    if splits_hz is None:
        splits_hz = [hz for hz in (250, 2000) if hz < nyquist]
    edges = np.r_[0.0, _vector(splits_hz, "splits_hz"), nyquist]
    if np.any(np.diff(edges) <= 0):
        raise ValueError("splits_hz must increase strictly between zero and Nyquist")
    return edges


@revision(1)
@describe
def band_power_curve(
    audio: np.ndarray,
    sample_rate: int,
    *,
    splits_hz: list[float] | None = None,
    window_s: float | None = None,
    hop_s: float | None = None,
) -> dict:
    """Measure linear band power in complete rectangular windows.

    starts_s (seconds) indexes rows of power (linear mean square), averaged
    across channels. edges_hz (Hz) bounds columns as in band_energy_ratio.
    Include DC and Nyquist, assigning split bins to the upper band.
    window_samples (samples) defaults to the entire input and hop_samples
    (samples) defaults to the window. No padding or partial windows.
    """
    x = _input(audio, sample_rate)
    return _power_grid(x, sample_rate, splits_hz, window_s, hop_s)


def _power_grid(x, sample_rate, splits_hz, window_s, hop_s):
    edges = _band_edges(sample_rate, splits_hz)
    width = len(x) / sample_rate if window_s is None else window_s
    starts, n, h = window_grid(len(x), sample_rate, width, width if hop_s is None else hop_s)
    power = np.zeros((len(starts), len(edges) - 1))
    if len(starts):
        bins = np.arange(n // 2 + 1) * sample_rate / n
        cuts = np.searchsorted(bins, edges[1:-1])
        for row, start in zip(power, starts, strict=True):
            block = x[start : start + n]
            if np.all(block == block[0]):
                row[0] = np.mean(block[0] ** 2)
                continue
            p = np.mean(abs(np.fft.rfft(block, axis=0) / n) ** 2, axis=1)
            # Fold negative frequencies into positive bins except DC and Nyquist.
            p[1 : (n + 1) // 2] *= 2
            row[:] = [v.sum() for v in np.split(p, cuts)]
    return {
        "starts_s": starts / sample_rate,
        "edges_hz": edges.tolist(),
        "power": power,
        "window_samples": n,
        "hop_samples": h,
    }


@revision(1)
@describe
def band_side_share_curve(
    audio: np.ndarray,
    sample_rate: int,
    *,
    splits_hz: list[float] | None = None,
    window_s: float | None = None,
    hop_s: float | None = None,
    floor: float = 1e-12,
) -> dict:
    """Measure the fraction of each band's power in the stereo side signal.

    side_share (fraction) has one row per complete window and one column per band.
    Divide side power by mid plus side power, with mid = (L+R)/2, side = (L-R)/2.
    Mono is dual mono. Return NaN where total power is at or below floor (FS^2).
    starts_s (seconds) and edges_hz (Hz) follow band_power_curve. window_samples
    (samples) defaults to the whole clip and hop_samples (samples) to one window.
    """
    x = _input(audio, sample_rate)
    if x.shape[1] > 2:
        raise ValueError("band_side_share_curve requires mono or stereo")
    if not _finite(floor) or floor < 0:
        raise ValueError("floor must be finite and nonnegative")
    left, right = x[:, :1], x[:, -1:]
    mid = 0.5 * left + 0.5 * right
    side = 0.5 * left - 0.5 * right
    result = _power_grid(mid, sample_rate, splits_hz, window_s, hop_s)
    side_power = _power_grid(side, sample_rate, splits_hz, window_s, hop_s)["power"]
    total = result.pop("power") + side_power
    result["side_share"] = np.divide(
        side_power, total, out=np.full_like(total, np.nan), where=total > floor
    )
    result["floor"] = float(floor)
    return result


def _bands(audio, sample_rate, splits_hz):
    x = _input(audio, sample_rate)
    edges = _band_edges(sample_rate, splits_hz)
    # Sum channel powers in bounded, non-overlapping blocks. The final partial
    # block is zero-padded to the same frequency grid, so Parseval weights match.
    n = min(len(x), int(sample_rate))
    bins = np.arange(n // 2 + 1) * sample_rate / n
    cuts = np.searchsorted(bins, edges[1:-1])
    power = np.zeros(len(bins))
    peak = np.max(np.abs(x))
    if peak:
        # A constant channel contributes only DC. Account for its full energy
        # analytically so neither FFT roundoff nor padding adds spurious bands.
        constant = x.min(axis=0) == x.max(axis=0)
        power[0] = n * len(x) * np.sum((x[0, constant] / peak) ** 2)
        if not constant.all():
            for start in range(0, len(x), n):
                block = x[start : start + n, ~constant]
                spectrum = np.fft.rfft(block / peak, n=n, axis=0)
                power += (np.abs(spectrum) ** 2).sum(axis=1)
        power[1 : (n + 1) // 2] *= 2
    total = power.sum()
    shares = [float(v.sum() / total) if total else None for v in np.split(power, cuts)]
    return {"edges_hz": edges.tolist(), "shares": shares}


@revision(2)
@describe
def band_energy_ratio(
    audio: np.ndarray,
    sample_rate: int,
    *,
    splits_hz: list[float] | None = None,
) -> dict:
    """Partition whole-clip energy across channels by frequency.

    edges_hz (Hz) includes zero, splits_hz (default 250, 2000 below Nyquist)
    and Nyquist. shares (list of fractions) sum to one, with None entries on silence.
    A bin at a split goes to the upper band. Includes DC and Nyquist.
    """
    return _bands(audio, sample_rate, splits_hz)


@revision(2)
@describe
def tonal_balance(
    audio: np.ndarray,
    sample_rate: int,
    *,
    splits_hz: list[float] | None = None,
    reference: list[float] | None = None,
    reference_audio: np.ndarray | None = None,
    min_share: float = 1e-24,
) -> dict:
    """Compare band energy with a recording or positive band weights.

    Pass reference_audio at the same sample rate (CLI: an audio file path),
    or reference as one positive weight per band. Omit both for equal power
    per Hz. Each recording uses its own total energy and the same splits.

    edges_hz (Hz) and shares (fractions) follow band_energy_ratio.
    reference_shares (fractions) are the normalized target. A silent recording
    has None entries in its own share list. delta_db (dB) is a list of
    10 log10(share/reference) values, with None where either share is undefined
    or at most min_share (fraction). Set min_share=0 to compare all positive shares.
    """
    if reference is not None and reference_audio is not None:
        raise ValueError("choose either reference or reference_audio")
    if (
        isinstance(min_share, (bool, np.bool_))
        or not isinstance(min_share, (float, int, np.floating, np.integer))
        or not 0 <= min_share < 1
    ):
        raise ValueError("min_share must be a fraction in [0, 1)")
    result = _bands(audio, sample_rate, splits_hz)
    if reference_audio is not None:
        target = _bands(reference_audio, sample_rate, splits_hz)["shares"]
    else:
        widths = np.diff(result["edges_hz"])
        weights = widths if reference is None else _vector(reference, "reference")
        if weights.shape != widths.shape or np.any(weights <= 0):
            raise ValueError("reference must have one positive weight per band")
        weights /= weights.max()
        weights /= weights.sum()
        if not np.all(weights > 0):
            raise ValueError("reference weights are too far apart to normalize")
        target = weights.tolist()
    result["reference_shares"] = target
    result["min_share"] = float(min_share)
    result["delta_db"] = [
        10 * (math.log10(s) - math.log10(r))
        if s is not None and r is not None and min(s, r) > min_share
        else None
        for s, r in zip(result["shares"], target, strict=True)
    ]
    return result


@revision(1)
@describe
def gammatone_filterbank(
    audio: np.ndarray,
    sample_rate: int,
    *,
    bands: int = 24,
    low_hz: float = 80.0,
    high_hz: float | None = None,
    window_s: float = 0.05,
) -> dict:
    """Measure channel-pooled RMS in overlapping fourth-order FIR auditory bands.

    centers_hz (Hz) are evenly spaced on the ERB-rate scale, up to high_hz
    (default min of 8000 Hz and 0.45 times sample rate). times_s (s) are
    starts and ends_s (s) the exclusive ends of windows of window_samples (frames), with a short
    final window. rms (linear amplitude, bands by windows) uses causal filters
    starting at rest, without delay compensation or trailing ring-out.
    """
    x = _input(audio, sample_rate)
    if isinstance(bands, bool) or not isinstance(bands, (int, np.integer)) or not 2 <= bands <= 256:
        raise ValueError("bands must be an integer from 2 to 256")
    if high_hz is None:
        high_hz = min(8000.0, 0.45 * sample_rate)
    for name, value in (("low_hz", low_hz), ("high_hz", high_hz), ("window_s", window_s)):
        if (
            isinstance(value, (bool, np.bool_))
            or not isinstance(value, (float, int, np.floating, np.integer))
            or not math.isfinite(value)
        ):
            raise ValueError(f"{name} must be a finite number")
    if not 0 < low_hz < high_hz < sample_rate / 2:
        raise ValueError("require 0 < low_hz < high_hz < Nyquist")
    if not 0.5 < window_s * sample_rate <= np.iinfo(np.int64).max:
        raise ValueError("window_s must round to a positive frame count")
    width = round(window_s * sample_rate)
    starts = np.arange(0, len(x), width)
    counts = np.diff(np.r_[starts, len(x)])
    offset = 1 / 0.00437
    centers = np.geomspace(low_hz + offset, high_hz + offset, bands) - offset
    centers[0], centers[-1] = low_hz, high_hz
    rms = np.empty((bands, len(starts)))
    for i, hz in enumerate(centers):
        taps, _ = signal.gammatone(
            hz, "fir", order=4, numtaps=max(2, round(0.08 * sample_rate)), fs=sample_rate
        )
        gain = abs(signal.freqz(taps, worN=[hz], fs=sample_rate)[1][0])
        if not 0 < gain < math.inf:
            raise ValueError("cannot normalize this gammatone band")
        power = np.zeros(len(starts))
        for channel in x.T:
            y = signal.oaconvolve(channel, taps / gain)[: len(x)]
            power += np.add.reduceat(y * y, starts)
        rms[i] = np.sqrt(power / counts / x.shape[1])
    return {
        "centers_hz": centers.tolist(),
        "times_s": (starts / sample_rate).tolist(),
        "ends_s": ((starts + counts) / sample_rate).tolist(),
        "window_samples": width,
        "rms": rms,
    }


ANALYSES = (
    panning,
    band_energy_ratio,
    band_power_curve,
    band_side_share_curve,
    tonal_balance,
    gammatone_filterbank,
)
