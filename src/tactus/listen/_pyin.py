"""Owned probabilistic YIN (pYIN) core behind `pitch.pyin`.

Frame-wise YIN difference, cumulative mean normalisation and parabolic refinement, a beta
prior over thresholds with a Boltzmann prior over troughs, candidate probabilities on a
semitone/`resolution` pitch grid, and a voiced/unvoiced Viterbi with a banded pitch
transition. The algorithm and its conventions follow librosa 1.0.0's `librosa.pyin`
(ISC; see LICENSE.librosa) and Mauch & Dixon (2014); the code is a NumPy/SciPy rewrite
(closed-form Boltzmann and beta priors, banded Viterbi) that does not import librosa.

Reads: numpy · scipy.fft/special
"""

from __future__ import annotations

import numpy as np
from scipy.fft import irfft, next_fast_len, rfft
from scipy.signal.windows import triang
from scipy.special import betainc

_N_THRESHOLDS = 100
_BETA = (2.0, 18.0)
_BOLTZMANN = 2.0
_NO_TROUGH_PROB = 0.01
_TRANSITION_MIN_PROB = 1e-4
_CHUNK = 64
_TINY = np.finfo(np.float64).tiny


def pyin(
    x: np.ndarray,
    sample_rate: int,
    *,
    fmin: float,
    fmax: float,
    frame_length: int,
    hop: int,
    resolution: float,
    max_transition_rate: float,
    switch_prob: float,
) -> dict[str, np.ndarray]:
    """Return per-frame `f0` (NaN unvoiced), `voiced` and `voiced_prob` for mono `x`."""
    min_period = int(np.floor(sample_rate / fmax))
    max_period = min(int(np.ceil(sample_rate / fmin)), frame_length - 1)
    bins_per_semitone = int(np.ceil(1.0 / resolution))
    n_bins = int(np.floor(12 * bins_per_semitone * np.log2(fmax / fmin))) + 1

    padded = np.pad(x, (frame_length // 2, frame_length // 2))
    n_frames = 1 + (len(padded) - frame_length) // hop

    thresholds = np.linspace(0.0, 1.0, _N_THRESHOLDS + 1)
    beta_probs = np.diff(betainc(_BETA[0], _BETA[1], thresholds))
    below_mass = np.concatenate([[0.0], np.cumsum(beta_probs)])

    candidates: list[tuple[np.ndarray, np.ndarray]] = []
    voiced_prob = np.zeros(n_frames)
    for first in range(0, n_frames, _CHUNK):
        last = min(first + _CHUNK, n_frames)
        index = np.arange(first, last)[:, None] * hop + np.arange(frame_length)[None, :]
        yin = _normalised_difference(padded[index], min_period, max_period)
        shifts = _parabolic_shifts(yin)
        probs = _trough_probabilities(yin, thresholds, beta_probs, below_mass)
        for row in range(last - first):
            bins, p = _frame_candidates(
                probs[row], shifts[row], sample_rate, min_period, fmin, n_bins, bins_per_semitone
            )
            candidates.append((bins, p))
            voiced_prob[first + row] = np.clip(p.sum(), 0.0, 1.0)

    states = _viterbi(
        candidates,
        voiced_prob,
        n_bins,
        max_transition=round(max_transition_rate * 12 * hop / sample_rate),
        bins_per_semitone=bins_per_semitone,
        switch_prob=switch_prob,
    )
    freqs = fmin * 2.0 ** (np.arange(n_bins) / (12 * bins_per_semitone))
    voiced = states < n_bins
    f0 = np.where(voiced, freqs[states % n_bins], np.nan)
    return {"f0": f0, "voiced": voiced, "voiced_prob": voiced_prob}


def _normalised_difference(frames: np.ndarray, min_period: int, max_period: int) -> np.ndarray:
    """Cumulative mean normalised difference, shape (frames, max_period - min_period + 1)."""
    length = frames.shape[1]
    size = next_fast_len(2 * length - 1, real=True)
    power = np.abs(rfft(frames, n=size, axis=1)) ** 2
    acf = irfft(power, n=size, axis=1)[:, : max_period + 1]
    energy = np.cumsum(np.square(frames), axis=1)
    diff = np.zeros((frames.shape[0], max_period + 1))
    diff[:, 1:] = 2 * (acf[:, :1] - acf[:, 1:]) - energy[:, :max_period]
    lags = np.arange(1, max_period + 1)
    mean = np.cumsum(diff[:, 1:], axis=1) / lags
    return diff[:, min_period : max_period + 1] / (mean[:, min_period - 1 : max_period] + _TINY)


def _parabolic_shifts(yin: np.ndarray) -> np.ndarray:
    """Offset of each bin's local parabola optimum; 0 beyond one bin and at the edges."""
    shifts = np.zeros_like(yin)
    a = yin[:, 2:] + yin[:, :-2] - 2 * yin[:, 1:-1]
    b = (yin[:, 2:] - yin[:, :-2]) / 2
    with np.errstate(divide="ignore", invalid="ignore"):
        inner = np.where(np.abs(b) >= np.abs(a), 0.0, -b / a)
    shifts[:, 1:-1] = inner
    return shifts


def _trough_probabilities(yin, thresholds, beta_probs, below_mass) -> np.ndarray:
    """Probability that each lag is chosen, marginalised over the threshold prior."""
    frames, lags = yin.shape
    trough = np.zeros((frames, lags), dtype=bool)
    trough[:, 1:-1] = (yin[:, 1:-1] < yin[:, :-2]) & (yin[:, 1:-1] <= yin[:, 2:])
    trough[:, 0] = yin[:, 0] < yin[:, 1]
    counts = trough.sum(axis=1)
    width = int(counts.max()) if frames else 0
    probs = np.zeros((frames, lags))
    if width == 0:
        return probs
    rank = np.cumsum(trough, axis=1) - 1
    rows, cols = np.nonzero(trough)
    heights = np.full((frames, width), np.inf)
    where = np.full((frames, width), -1, dtype=int)
    heights[rows, rank[rows, cols]] = yin[rows, cols]
    where[rows, rank[rows, cols]] = cols
    below = heights[:, :, None] < thresholds[None, None, 1:]
    position = np.cumsum(below, axis=1) - 1
    count = below.sum(axis=1)[:, None, :]
    lam = _BOLTZMANN
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        prior = (
            (1 - np.exp(-lam)) * np.exp(-lam * position) / (1 - np.exp(-lam * count))
        )
    prior = np.where(below & (count > 0), prior, 0.0)
    weight = prior @ beta_probs
    best = np.argmin(heights, axis=1)
    missed = (~below[np.arange(frames), best, :]).sum(axis=1)
    weight[np.arange(frames), best] += _NO_TROUGH_PROB * below_mass[missed]
    valid = where >= 0
    r = np.broadcast_to(np.arange(frames)[:, None], where.shape)
    probs[r[valid], where[valid]] = weight[valid]
    return probs


def _frame_candidates(prob, shift, sample_rate, min_period, fmin, n_bins, per_semitone):
    """Pitch-grid bins and probabilities of one frame's non-zero lags, later lags win ties."""
    lag = np.flatnonzero(prob)
    if lag.size == 0:
        return np.empty(0, dtype=int), np.empty(0)
    period = min_period + lag + shift[lag]
    bin_index = 12 * per_semitone * np.log2(sample_rate / period / fmin)
    bin_index = np.clip(np.round(bin_index), 0, n_bins).astype(int)
    keep = bin_index < n_bins
    bin_index, p = bin_index[keep], prob[lag][keep]
    # Several lags may land on one bin; the last (longest period) assignment wins.
    final = np.zeros(bin_index.size, dtype=bool)
    _, last = np.unique(bin_index[::-1], return_index=True)
    final[bin_index.size - 1 - last] = True
    return bin_index[final], p[final]


def _band(n: int, width: int) -> np.ndarray:
    """Row-normalised triangular pitch transition as (n, width) with column d = target - source + half."""
    half = width // 2
    tri = triang(width)
    band = np.zeros((n, 2 * half + 1))
    start = (n - width) // 2
    for i in range(n):
        cols = (start + np.arange(width) + n // 2 + i + 1) % n
        keep = (cols >= i - half) & (cols <= i + half)
        band[i, cols[keep] - i + half] = tri[keep]
    return band / band.sum(axis=1, keepdims=True)


def _viterbi(candidates, voiced_prob, n_bins, *, max_transition, bins_per_semitone, switch_prob):
    n_frames = len(candidates)
    width = max_transition * bins_per_semitone + 1
    half = width // 2
    local = _band(n_bins, width)

    def log_band(factor):
        value = factor * local
        out = np.log(value + _TINY)
        out[out < np.log(_TRANSITION_MIN_PROB + _TINY)] = -np.inf
        # Re-index by target: row j, column k holds source i = j - half + k.
        sources = np.arange(n_bins)[:, None] - half + np.arange(2 * half + 1)[None, :]
        ok = (sources >= 0) & (sources < n_bins)
        gathered = np.full((n_bins, 2 * half + 1), -np.inf)
        k = 2 * half - np.arange(2 * half + 1)[None, :]
        gathered[ok] = out[np.where(ok, sources, 0), np.broadcast_to(k, ok.shape)][ok]
        return gathered

    stay = log_band(1.0 - switch_prob)
    swap = log_band(switch_prob)
    eps = _TINY
    log_init = np.log(1.0 / (2 * n_bins) + eps)
    value = np.empty(2 * n_bins)
    pointer = np.zeros((n_frames, 2 * n_bins), dtype=np.uint16 if 2 * n_bins < 65536 else np.uint32)

    def observation(t):
        bins, p = candidates[t]
        voiced = np.full(n_bins, np.log(eps))
        voiced[bins] = np.log(p + eps)
        unvoiced = np.full(n_bins, np.log((1.0 - voiced_prob[t]) / n_bins + eps))
        return voiced, unvoiced

    v, u = observation(0)
    value[:n_bins], value[n_bins:] = v + log_init, u + log_init
    pad = np.full(half, -np.inf)
    for t in range(1, n_frames):
        prev_v = np.lib.stride_tricks.sliding_window_view(
            np.concatenate([pad, value[:n_bins], pad]), 2 * half + 1
        )
        prev_u = np.lib.stride_tricks.sliding_window_view(
            np.concatenate([pad, value[n_bins:], pad]), 2 * half + 1
        )
        v_stay, v_swap = prev_v + stay, prev_u + swap
        u_stay, u_swap = prev_u + stay, prev_v + swap
        sources = np.arange(n_bins)[:, None] - half
        best = []
        for stay_c, swap_c, base in ((v_stay, v_swap, 0), (u_stay, u_swap, n_bins)):
            ks = np.argmax(stay_c, axis=1)
            kw = np.argmax(swap_c, axis=1)
            vs = stay_c[np.arange(n_bins), ks]
            vw = swap_c[np.arange(n_bins), kw]
            use_swap = vw > vs
            cost = np.where(use_swap, vw, vs)
            src = np.where(use_swap, kw, ks)[:, None] + sources
            origin = src[:, 0] + np.where(use_swap, n_bins - base, base)
            best.append((cost, origin))
        v, u = observation(t)
        value[:n_bins] = v + best[0][0]
        value[n_bins:] = u + best[1][0]
        pointer[t, :n_bins] = best[0][1]
        pointer[t, n_bins:] = best[1][1]

    states = np.zeros(n_frames, dtype=np.int64)
    states[-1] = np.argmax(value)
    for t in range(n_frames - 2, -1, -1):
        states[t] = pointer[t + 1, states[t + 1]]
    return states
