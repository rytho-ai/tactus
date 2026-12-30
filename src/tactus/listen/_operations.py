"""Composable array operations on listening results."""

from collections.abc import Callable, Mapping
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike


def _finite(value: float) -> bool:
    return (
        isinstance(value, (int, float, np.integer, np.floating))
        and not isinstance(value, (bool, np.bool_))
        and np.isfinite(value)
    )


def power_ratio_db(power: ArrayLike, reference: ArrayLike, *, floor: float = 0.0) -> np.ndarray:
    """Broadcast linear powers. Return 10 log10(power/reference), NaN for missing or either <=floor."""
    if not _finite(floor) or floor < 0:
        raise ValueError("floor must be finite and nonnegative")
    a, b = np.broadcast_arrays(np.asarray(power, float), np.asarray(reference, float))
    valid = (a > floor) & (b > floor) & np.isfinite(a) & np.isfinite(b)
    out = np.full(a.shape, np.nan)
    out[valid] = 10 * (np.log10(a[valid]) - np.log10(b[valid]))
    return out


def event_reduce(
    times_s: ArrayLike,
    values: ArrayLike,
    events_s: ArrayLike,
    *,
    start_s: float,
    end_s: float,
    reduce: Callable[[np.ndarray], float],
) -> np.ndarray:
    """Reduce finite values in [event + start_s, event + end_s) in seconds.

    Supply sorted times and a scalar reducer. Compare times at nanosecond
    precision. Preserve event order, with NaN for empty intervals.
    """
    if not _finite(start_s) or not _finite(end_s) or not callable(reduce):
        raise ValueError("supply finite offsets and a callable reducer")
    t = np.asarray(times_s, float)
    y = np.asarray(values, float)
    e = np.asarray(events_s, float)
    if t.ndim != 1 or t.shape != y.shape or e.ndim != 1 or not start_s < end_s:
        raise ValueError("invalid intervals or series")
    if not np.isfinite(t).all() or not np.isfinite(e).all() or (np.diff(t) < 0).any():
        raise ValueError("use sorted, finite times and finite events")
    lo, hi = np.searchsorted(np.rint(t * 1e9), np.rint((e + np.array([[start_s], [end_s]])) * 1e9))
    result = np.full(len(e), np.nan)
    for i, (a, b) in enumerate(zip(lo, hi, strict=True)):
        part = y[a:b]
        part = part[np.isfinite(part)]
        if part.size:
            result[i] = reduce(part)
    return result


def mean_spectrum(
    result: Mapping[str, ArrayLike],
    *,
    scale: Literal["magnitude", "power"],
    min_rms_ratio: float | None = None,
) -> np.ndarray:
    """Average spectral.stft frames in linear magnitude or power per bin.

    Optionally keep only frames whose spectral RMS exceeds min_rms_ratio
    times the peak spectral RMS. No selected frames gives zeros.
    """
    if scale not in ("magnitude", "power"):
        raise ValueError("invalid scale")
    if min_rms_ratio is not None and (not _finite(min_rms_ratio) or not 0 <= min_rms_ratio <= 1):
        raise ValueError("min_rms_ratio must be in [0, 1]")
    db = np.asarray(result.get("level_db"), float)
    if db.ndim != 2 or not db.shape[0] or np.isnan(db).any() or np.isposinf(db).any():
        raise ValueError("expected level_db[frequency, frame] with finite levels or -inf")
    if not db.shape[1]:
        return np.zeros(len(db))
    power = 10.0 ** (db / 10)
    if min_rms_ratio is not None:
        rms = np.sqrt(power.mean(axis=0))
        power = power[:, rms > min_rms_ratio * rms.max()]
    if not power.shape[1]:
        return np.zeros(len(power))
    if scale == "magnitude":
        np.sqrt(power, out=power)
    return power.mean(axis=1)


def frequency_quantiles(freqs_hz: ArrayLike, mass: ArrayLike, q: ArrayLike) -> np.ndarray:
    """Return the first Hz bin reaching each cumulative fraction in (0, 1].

    Supply increasing frequencies and nonnegative linear mass per bin.
    The result has the shape of q, with NaN for zero total mass.
    """
    f, p = np.asarray(freqs_hz, float), np.asarray(mass, float)
    if f.ndim != 1 or not f.size or f.shape != p.shape or np.any(np.diff(f) <= 0):
        raise ValueError("need matching, ordered bins")
    if not np.isfinite(f).all() or not np.isfinite(p).all() or np.any(p < 0):
        raise ValueError("invalid frequency or mass")
    v = np.asarray(q, float)
    if not np.all((v > 0) & (v <= 1)):
        raise ValueError("invalid fraction")
    if p.max() >= np.finfo(float).max / len(p):
        p = p / p.max()
    s = p.cumsum()
    if not s[-1]:
        return np.full(v.shape, np.nan)
    return np.asarray(f[np.searchsorted(s, s[-1] * v)])


def column_stats(
    rows: ArrayLike,
    *,
    percentiles: ArrayLike | None = None,
    reduce: Callable[[np.ndarray], float] | None = None,
) -> dict:
    """Summarize a matrix of observations (rows) and matching features (columns).

    Return values[statistic, feature] and counts[feature]. Use linear percentiles
    in the requested order (default 10, 50, 90), or pass a scalar reducer instead.
    A reducer receives a copy of each nonempty column's finite values in row order
    and returns one value, keeping the leading dimension of size one. None, NaN
    and infinities are missing. An empty column has NaN values and count zero.
    """
    data = np.asarray(rows, dtype=float)
    if data.ndim != 2:
        raise ValueError("rows must be a two-dimensional measurement matrix")
    if reduce is not None:
        if percentiles is not None or not callable(reduce):
            raise ValueError("choose percentiles or a callable reduce")
        size = 1
    else:
        q = np.atleast_1d(np.asarray((10, 50, 90) if percentiles is None else percentiles, float))
        if q.ndim != 1 or not q.size or not np.all((q >= 0) & (q <= 100)):
            raise ValueError("percentiles must be a nonempty vector in [0, 100]")
        size = len(q)
    valid = np.isfinite(data)
    counts = valid.sum(axis=0)
    values = np.full((size, data.shape[1]), np.nan)
    for j in np.flatnonzero(counts):
        column = data[valid[:, j], j]
        if reduce is None:
            values[:, j] = np.percentile(column, q)
        else:
            value = reduce(column)
            if np.ndim(value) != 0:
                raise ValueError("reduce must return a scalar")
            values[0, j] = value
    return {"values": values, "counts": counts}


def compare(
    current: dict,
    reference: dict,
    *,
    field: str,
    mode: Literal["difference", "power_db"] = "difference",
    floor: float = 0.0,
) -> float | np.ndarray:
    """Return current minus reference in field units, or the dB ratio of linear powers.

    Require identical selected descriptors, shapes, coordinates and interval support.
    No broadcasting or musical alignment. Missing and nonfinite pairs yield NaN.
    For power_db, either power at or below floor also yields NaN.
    """
    from .schema import _comparison_field

    if mode not in ("difference", "power_db"):
        raise ValueError("mode must be 'difference' or 'power_db'")
    if mode == "difference" and floor != 0:
        raise ValueError("floor applies only to mode='power_db'")
    desc, x, axes = _comparison_field(current, field)
    other, y, ref_axes = _comparison_field(reference, field)
    if desc != other:
        raise ValueError(f"{field}: different field descriptions")
    if x.shape != y.shape:
        raise ValueError(f"{field}: different data shapes")
    for axis, coordinates in axes.items():
        pairs = zip(coordinates, ref_axes[axis], strict=True)
        if any(not np.array_equal(u, v) for u, v in pairs):
            raise ValueError(f"{field}: different {axis} coordinates or window support")
    if mode == "power_db":
        delta = power_ratio_db(x, y, floor=floor)
    else:
        valid = np.isfinite(x) & np.isfinite(y)
        delta = np.subtract(x, y, where=valid, out=np.full_like(x, np.nan))
    return float(delta) if delta.ndim == 0 else delta
