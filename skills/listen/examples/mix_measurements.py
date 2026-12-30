"""Copy these measurement recipes into a project and adjust the comparison rules.

Use recordings at the same sample rate. For windowed comparisons, align both
versions to the same start and length first. Differences are always current minus reference.
"""

import numpy as np

from tactus import listen


def compare_mix(audio, reference, sr, *, splits_hz=None):
    """Compare whole stereo recordings of any duration without normalizing gain.

    RMS changes are in dB. Side and band share changes are in percentage points.
    """
    pair = (audio, reference)
    levels = [listen.level.rms(x, sr) for x in pair]
    stereo = [listen.mix.panning(x, sr) for x in pair]
    bands = [listen.mix.band_energy_ratio(x, sr, splits_hz=splits_hz) for x in pair]
    return {
        "rms_db": listen.compare(*levels, field="rms_dbfs"),
        "side_pp": 100 * listen.compare(*stereo, field="side_share"),
        "edges_hz": bands[0]["edges_hz"],
        "bands_pp": 100 * listen.compare(*bands, field="shares"),
    }


def reference_profile(references, sr, *, splits_hz=None, percentiles=(10, 50, 90)):
    """Summarize whole-clip band shares. Each non-silent reference has one vote."""
    measurements = [
        listen.mix.band_energy_ratio(audio, sr, splits_hz=splits_hz) for audio in references
    ]
    if not measurements:
        raise ValueError("supply at least one reference recording")
    stats = listen.column_stats([m["shares"] for m in measurements], percentiles=percentiles)
    # Independently computed percentiles need not sum to one.
    return {"edges_hz": measurements[0]["edges_hz"], **stats}


def transient_prominence(audio, sr, events_s):
    """Compare peak and background around supplied event times, in dB.

    Use the END of each complete 10 ms RMS window as its timestamp. Missing
    background or peak yields NaN. Negative differences are preserved.
    """
    curve = listen.level.rms_curve(audio, sr, window_s=0.01, hop_s=0.01)
    values = curve["times_s"], curve["rms_dbfs"], events_s
    background = listen.event_reduce(*values, start_s=-0.30, end_s=-0.02, reduce=np.median)
    peak = listen.event_reduce(*values, start_s=0, end_s=0.08, reduce=np.max)
    return peak - background


def spectral_difference(audio, reference, sr, *, splits_hz=None, window_s=0.1, floor=1e-12):
    """Compare aligned, non-overlapping windows without removing overall gain."""
    if len(audio) != len(reference):
        raise ValueError("align both recordings to the same length")
    current, target = [
        listen.band_power_curve(x, sr, splits_hz=splits_hz, window_s=window_s)
        for x in (audio, reference)
    ]
    return {
        "starts_s": current["starts_s"],
        "edges_hz": current["edges_hz"],
        "delta_db": listen.compare(current, target, field="power", mode="power_db", floor=floor),
    }


def envelope_difference(audio, reference, sr, *, gate_db=-60):
    """Compare level contours in dBFS at 10 ms window ends.

    Keep pairs above the gate in both recordings. A constant gain change can
    leave correlation at one, so inspect the signed differences as well.
    """
    if len(audio) != len(reference):
        raise ValueError("align both recordings to the same length")
    curves = [listen.level.rms_curve(x, sr, window_s=0.01, hop_s=0.01) for x in (audio, reference)]
    x, y = [np.asarray(c["rms_dbfs"], dtype=float) for c in curves]
    keep = np.isfinite(x) & np.isfinite(y) & (x > gate_db) & (y > gate_db)
    delta = np.full_like(x, np.nan)
    delta[keep] = x[keep] - y[keep]
    corr = np.nan
    if keep.sum() >= 3 and min(np.ptp(x[keep]), np.ptp(y[keep])) > 1e-9:
        corr = float(np.corrcoef(x[keep], y[keep])[0, 1])
    return {"times_s": curves[0]["times_s"], "delta_db": delta, "correlation": corr}
